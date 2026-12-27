from decimal import Decimal as D
from typing import Literal

from pydantic import Field

from .forecast import Name, Rate, cents
from .menu import Pack, Quantity, Unit
from .statements import CalendarDay, Cents, Model


class Purchase(Model):
    description: Name
    quantity: Quantity
    unit: Unit
    unit_price: Cents
    size: Quantity
    ingredient: Name | None = None
    usable_percent: Rate | None = None
    approved: bool = False
    excluded: Name | None = None


class Invoice(Model):
    kind: Literal["invoice"]
    supplier: Name
    number: Name
    issued: CalendarDay
    due: CalendarDay | None = None
    status: Literal["paid", "unpaid"]
    obligation: bool = False
    tax: Cents | None
    freight: Cents | None
    fees: Cents | None
    credits: Cents | None
    total: Cents | None
    items: list[Purchase] = Field(min_length=1, max_length=100)
    portions: Quantity
    extraction: Literal["manual", "csv-1", "pdf-1"] = "manual"


def reconcile(bill: Invoice) -> tuple[list[Pack], str | None]:
    if (
        bill.tax is None
        or bill.freight is None
        or bill.fees is None
        or bill.credits is None
        or bill.total is None
    ):
        raise ValueError("Check every invoice total. Enter 0 only for verified zeros.")
    amount = int(bill.tax) + int(bill.freight) + int(bill.fees) - int(bill.credits)
    if int(bill.credits) < 0 or (bill.due and bill.due < bill.issued):
        raise ValueError("Enter credits as positive deductions and check the due date.")
    prices = []
    for i, item in enumerate(bill.items, 1):
        if item.excluded:
            if item.approved:
                raise ValueError("Remove approval on excluded lines.")
            continue
        if D(item.quantity) <= 0 or D(item.size) <= 0:
            raise ValueError(f"Line {i} needs a positive quantity and pack size.")
        line = cents(D(item.unit_price) * D(item.quantity))
        amount += int(line)
        if item.ingredient or item.approved:
            if not item.approved or not item.ingredient or not item.usable_percent:
                raise ValueError(
                    f"Approve the ingredient and yield on line {i} or clear its mapping."
                )
            prices.append(
                Pack(
                    ingredient=item.ingredient,
                    product=item.description,
                    supplier=bill.supplier,
                    effective=bill.issued,
                    packs=item.quantity,
                    size=item.size,
                    unit=item.unit,
                    cost=line,
                    usable_percent=item.usable_percent,
                )
            )
    if not any(not item.excluded for item in bill.items) or amount != int(bill.total):
        raise ValueError(
            "Included lines plus tax, freight and fees less credits must match the invoice total exactly."
        )
    if bill.obligation and (bill.status != "unpaid" or not bill.due or amount <= 0):
        raise ValueError(
            "Only positive unpaid bills with a due date can be offered as cash obligations."
        )
    return prices, bill.total if bill.obligation else None
