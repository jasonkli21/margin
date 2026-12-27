"""Calendar cash, independent of recognized profit."""

from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field

from .forecast import Horizon, Name, Rate, cents
from .statements import CalendarDay, Cents, Model, Month

DAY = timedelta(days=1)


class ExceptionDate(Model):
    scheduled: CalendarDay
    move_to: CalendarDay | None = None


class Event(Model):
    label: Name
    day: CalendarDay
    amount: Cents
    flow: Literal["receipt", "payment"]
    frequency: Literal["once", "weekly", "biweekly", "monthly"] = "once"
    until: CalendarDay | None = None
    status: Literal["confirmed", "estimated", "paid"] = "confirmed"
    exceptions: list[ExceptionDate] = Field(default=[], max_length=91)
    invoice: UUID | None = None
    replaces: CalendarDay | None = None


class Deposits(Model):
    forecast: UUID
    month: Month
    fee_percent: Rate
    delay: int = Field(ge=0, le=60)
    splits: int = Field(ge=1, le=31)


class Cash(Model):
    kind: Literal["cash"]
    name: Name
    start: CalendarDay
    opening: Cents
    reserve: Cents
    opening_status: Literal["confirmed", "estimated"]
    events: list[Event] = Field(max_length=100)
    deposits: list[Deposits] = Field(default=[], max_length=6)
    alternative_to: UUID | None = None


class Flow(Model):
    label: str
    day: CalendarDay
    signed: str
    estimated: bool
    source: UUID | None = None


class Balance(Model):
    day: CalendarDay
    opening: str
    receipts: str
    payments: str
    closing: str


class Week(Balance):
    end: date
    low: str
    low_day: date


class Schedule(Model):
    kind: Literal["schedule"] = "schedule"
    engine: str = "cash-1.0.2"
    flows: list[Flow]
    days: list[Balance]
    weeks: list[Week]
    low_day: date
    low: str
    gap: str
    below: date | None
    negative: date | None
    gross_sales: str
    processing_fees: str
    outside: list[str]
    gap_day: date | None


def allocate(amount: int, count: int) -> list[int]:
    q, r = divmod(amount, count)
    return [q + int(i < r) for i in range(count)]


def occurrences(event: Event, start: date, end: date) -> list[date]:
    first = event.day
    if event.until and event.until < first:
        raise ValueError("End dates must be on or after the first occurrence.")
    changes = {e.scheduled: e.move_to for e in event.exceptions}
    if len(changes) != len(event.exceptions):
        raise ValueError("Change each occurrence only once.")

    def scheduled(d: date) -> bool:
        if d < first or (event.until and d > event.until):
            return False
        if event.frequency == "monthly":
            return d.day == min(first.day, monthrange(d.year, d.month)[1])
        if event.frequency == "once":
            return d == first
        return (d - first).days % (7 if event.frequency == "weekly" else 14) == 0

    if not all(map(scheduled, changes)):
        raise ValueError("Select an original scheduled date for each exception.")
    days = [start + i * DAY for i in range(91)]
    return [d for d in days if d not in changes and scheduled(d)] + [
        d for d in changes.values() if d and start <= d <= end
    ]


def schedule(p: Cash, forecasts: dict[UUID, Horizon]) -> Schedule:
    if p.start.year >= 9999 or int(p.reserve) < 0:
        raise ValueError("Check the first day and enter a nonnegative reserve.")
    end = p.start + 90 * DAY
    estimates: dict[date, Flow] = {}
    gross = fees = 0
    for dep in p.deposits:
        row = next((m for m in forecasts[dep.forecast].months if m.month == dep.month), None)
        rate = Decimal(dep.fee_percent)
        if not row or int(row.lines["sales"]) < 0 or not 0 <= rate <= 100:
            raise ValueError(
                "Choose a projected month with nonnegative sales and a fee from 0 to 100%."
            )
        amount = int(row.lines["sales"])
        fee = int(cents(Decimal(amount) * rate / 100))
        gross += amount
        fees += fee
        first = date.fromisoformat(dep.month + "-01")
        length = monthrange(first.year, first.month)[1]
        if (
            dep.splits > length
            or first.year >= 9999
            or sum(d.month == dep.month for d in p.deposits) > 1
        ):
            raise ValueError(
                "Use one deposit schedule per month, up to one split per calendar day."
            )
        for i, part in enumerate(allocate(amount - fee, dep.splits)):
            day = first + (dep.delay + ((i + 1) * length - 1) // dep.splits) * DAY
            if day in estimates:
                raise ValueError("Deposit schedules overlap. Choose different delays.")
            estimates[day] = Flow(
                label="Projected card deposit · " + dep.month,
                day=day,
                signed=str(part),
                estimated=True,
                source=dep.forecast,
            )
    flows = []
    invoices = set()
    outside = []
    for e in p.events:
        if int(e.amount) <= 0:
            raise ValueError("Enter a positive amount and select receipt or payment.")
        if (e.invoice or e.replaces) and e.exceptions:
            raise ValueError(
                "Change the event date directly for linked bills and settlements. Remove the link to skip one."
            )
        if e.invoice:
            if (
                e.invoice in invoices
                or e.frequency != "once"
                or e.flow != "payment"
                or e.status != "confirmed"
            ):
                raise ValueError("Include a reviewed bill only once as a confirmed payment.")
            invoices.add(e.invoice)
        if e.replaces and (
            e.flow != "receipt"
            or e.frequency != "once"
            or e.status == "estimated"
            or not estimates.pop(e.replaces, None)
        ):
            raise ValueError(
                "Replace an existing estimated deposit once with an identified settlement."
            )
        if e.status == "paid":
            if e.frequency != "once":
                raise ValueError(
                    "Mark only one-time events as already paid. Skip individual paid dates on recurring schedules."
                )
            continue
        dates = occurrences(e, p.start, end)
        if not dates:
            outside.append(e.label)
        for d in dates:
            flows.append(
                Flow(
                    label=e.label,
                    day=d,
                    signed=str(int(e.amount) * (1 if e.flow == "receipt" else -1)),
                    estimated=e.status == "estimated",
                    source=e.invoice,
                )
            )
    flows.extend(e for d, e in estimates.items() if p.start <= d <= end)
    if len(flows) > 1500:
        raise ValueError("Reduce the schedule to 1,500 occurrences.")
    flows.sort(key=lambda e: e.day)
    balance = int(p.opening)
    reserve = int(p.reserve)
    below = p.start if balance < reserve else None
    negative = p.start if balance < 0 else None
    days = []
    by_day: dict[date, list[int]] = {}
    for flow in flows:
        by_day.setdefault(flow.day, []).append(int(flow.signed))
    for i in range(91):
        day = p.start + i * DAY
        values = by_day.get(day, [])
        receipts = sum(max(v, 0) for v in values)
        payments = sum(max(-v, 0) for v in values)
        opening = balance
        balance += receipts - payments
        if balance < reserve and not below:
            below = day
        if balance < 0 and not negative:
            negative = day
        days.append(
            Balance(
                day=day,
                opening=str(opening),
                receipts=str(receipts),
                payments=str(payments),
                closing=str(balance),
            )
        )
    weeks = []
    for i in range(0, 91, 7):
        block = days[i : i + 7]
        low = min(block, key=lambda d: int(d.closing))
        weeks.append(
            Week(
                day=block[0].day,
                end=block[-1].day,
                opening=block[0].opening,
                closing=block[-1].closing,
                receipts=str(sum(int(d.receipts) for d in block)),
                payments=str(sum(int(d.payments) for d in block)),
                low=low.closing,
                low_day=low.day,
            )
        )
    tight = min(weeks, key=lambda w: int(w.low))
    return Schedule(
        outside=outside,
        gap_day=(p.start if int(p.opening) <= int(tight.low) else tight.low_day) if below else None,
        flows=flows,
        days=days,
        weeks=weeks,
        low=tight.low,
        low_day=tight.low_day,
        gap=str(max(0, reserve - min(int(p.opening), int(tight.low)))),
        below=below,
        negative=negative,
        gross_sales=str(gross),
        processing_fees=str(fees),
    )
