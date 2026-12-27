"""Read-only contract adapters. Transports are injected by synthetic tests only."""

from calendar import monthrange
from collections.abc import Callable, Iterator
from datetime import date, datetime
from functools import wraps
from typing import Any, Literal
from zoneinfo import ZoneInfo

from margin.application.contracts import Create
from margin.application.errors import Problem
from margin.application.service import digest
from margin.domain.invoice import Invoice
from margin.domain.menu import Mix, Sale
from margin.domain.statements import Inputs, Line, Model

from .csv_import import parse_amount

type Document = dict[str, Any]
type Fetch = Callable[[str | None, int], tuple[int, Document]]


class Delivery(Model):
    provider: Literal["quickbooks", "square", "file"]
    source: str
    fingerprint: str
    record: Create | Invoice | Mix


def delivery(
    provider: Literal["quickbooks", "square", "file"], source: str, record: Create | Invoice | Mix
) -> Delivery:
    return Delivery(
        provider=provider,
        source=source,
        fingerprint=digest(record.model_dump(mode="json")),
        record=record,
    )


def pages(fetch: Fetch, provider: Literal["quickbooks", "square"]) -> Iterator[Document]:
    """Square cursors or QuickBooks Account entity pages of 100, never report offsets."""
    cursor = None
    seen = set()
    for _ in range(20):
        for attempt in range(3):
            try:
                status, data = fetch(cursor, 5)
            except TimeoutError:
                status, data = 504, {}
            if status == 200 and not data.get("errors") and not data.get("Fault"):
                break
            if status == 429:
                raise Problem(429, "Provider rate limit. Wait before retrying.")
            if status < 500 or attempt == 2:
                raise Problem(422, "Incomplete provider response. Review a new import.")
        if provider == "square":
            cursor = data.get("cursor")
        else:
            query = data["QueryResponse"]
            count = len(query.get("Account", []))
            if count > 100 or query.get("startPosition", 1) != int(cursor or "1"):
                raise Problem(422, "Unexpected account page.")
            cursor = str(int(cursor or "1") + count) if count == 100 else None
        yield data
        if not cursor:
            return
        if cursor in seen:
            break
        seen.add(cursor)
    raise Problem(422, "Provider page limit or repeated cursor.")


def checked_payload[**P](parse: Callable[P, Delivery]) -> Callable[P, Delivery]:
    @wraps(parse)
    def checked(*args: P.args, **kwargs: P.kwargs) -> Delivery:
        try:
            return parse(*args, **kwargs)
        except (KeyError, ValueError, TypeError, AttributeError, OverflowError) as exc:
            raise Problem(422, "Incomplete provider data. Check the source and retry.") from exc

    return checked


@checked_payload
def quickbooks(report: Document, accounts: Fetch) -> Delivery:
    header = report["Header"]
    start = date.fromisoformat(header["StartPeriod"])
    end = date.fromisoformat(header["EndPeriod"])
    if (
        header["ReportName"] != "ProfitAndLoss"
        or header["Currency"] != "USD"
        or start.day != 1
        or end != start.replace(day=monthrange(start.year, start.month)[1])
        or header["ReportBasis"] not in ("Cash", "Accrual")
    ):
        raise Problem(422, "Choose one complete USD profit and loss month.")
    keys = {
        a["Id"]
        for page in pages(accounts, "quickbooks")
        for a in page["QueryResponse"].get("Account", [])
    }
    rows: list[Line] = []

    def visit(group: Document, depth: int) -> None:
        if depth > 12:
            raise Problem(422, "Report nesting exceeds the limit.")
        for row in group["Row"]:
            if row["type"] == "Section":
                if "Rows" in row:
                    visit(row["Rows"], depth + 1)
                continue
            if row["type"] != "Data" or len(row["ColData"]) != 2 or len(rows) >= 2000:
                raise Problem(422, "Use a single report column without split periods.")
            account, amount = row["ColData"]
            key = account["id"]
            if key not in keys:
                raise Problem(422, "Unknown account. Review account coverage.")
            rows.append(
                Line(
                    label=account["value"],
                    source_key=key,
                    key=key,
                    source=parse_amount(amount["value"]),
                    origin="csv",
                    row=len(rows) + 1,
                )
            )

    visit(report["Rows"], 0)
    if not rows:
        raise Problem(422, "No statement accounts.")
    month = start.isoformat()[:7]
    return delivery(
        "quickbooks",
        "ProfitAndLoss/" + month,
        Create(
            month=month,
            inputs=Inputs(basis=header["ReportBasis"].lower(), convention="magnitudes", lines=rows),
        ),
    )


def amount(field: Document) -> int:
    n = field["amount"]
    if field["currency"] != "USD" or type(n) is not int or n < 0:
        raise Problem(422, "Review currency and source amounts.")
    return n


@checked_payload
def square(fetch: Fetch, location: str, month: str, zone: str) -> Delivery:
    orders: dict[str, Document] = {}
    source_ids: set[str] = set()
    for page in pages(fetch, "square"):
        for order in page.get("orders", []):
            oid = order["id"]
            if (
                order["location_id"] != location
                or order["state"] != "COMPLETED"
                or order.get("refunds")
                and not order.get("returns")
            ):
                raise Problem(422, "Review location, status and unallocated returns.")
            if len(orders) >= 500 and oid not in orders:
                raise Problem(413, "Choose a smaller batch.")
            if orders.setdefault(oid, order) != order:
                raise Problem(409, "An order changed during pagination. Restart review.")
    sales = []
    for oid, order in sorted(orders.items()):
        timestamp = datetime.fromisoformat(order["closed_at"])
        if not timestamp.tzinfo:
            raise Problem(422, "Missing close timezone.")
        day = timestamp.astimezone(ZoneInfo(zone)).date()
        if day.isoformat()[:7] != month:
            raise Problem(422, "Order outside the selected local month.")
        lines = [(False, x) for x in order.get("line_items", [])]
        lines.extend(
            (True, x) for group in order.get("returns", []) for x in group["return_line_items"]
        )
        if not lines:
            raise Problem(422, "Check item-level coverage.")
        for returned, line in lines:
            gross = amount(line["gross_return_money" if returned else "gross_sales_money"])
            discount = amount(line["total_discount_money"])
            source_id = oid + "/" + line["uid"]
            if discount > gross or source_id in source_ids:
                raise Problem(422, "Review item discounts and duplicate order lines.")
            source_ids.add(source_id)
            net = gross - discount
            sales.append(
                Sale(
                    item=line["catalog_object_id"],
                    day=day,
                    quantity="0" if returned else line["quantity"],
                    returned=line["quantity"] if returned else "0",
                    refunds=str(net if returned else 0),
                    discounts=str(0 if returned else discount),
                    net=str(-net if returned else net),
                    source_id=source_id,
                )
            )
            if len(sales) > 500:
                raise Problem(413, "Choose a smaller batch.")
    name = "Square/" + location + "/" + month
    return delivery("square", name, Mix(kind="mix", name=name, month=month, sales=sales))
