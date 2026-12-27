"""Wide tables for analysis followed by all frozen assumptions and source references."""

from decimal import Decimal
from typing import Any, Protocol

from margin.domain.cash import Schedule
from margin.domain.forecast import GROUPS, Horizon, Tracking
from margin.domain.menu import Dish, MixReport, Repriced

from .workspace import WorkPreview


class Writer(Protocol):
    def row(self, *cells: object) -> None: ...


def workspace_csv(out: Writer, v: WorkPreview) -> None:
    r = v.result
    out.row("Margin", "USD", "Amounts in signed cents", "Version", v.id, r.engine)
    out.row(v.inputs.kind, v.title, v.sequence, v.zone)
    if isinstance(r, Horizon):
        out.row("Month", *GROUPS, "Gross", "Operating profit", "Margin (%)")
        for m in [*r.months, r.annual]:
            out.row(
                m.month,
                *(int(m.lines[g]) for g in GROUPS),
                int(m.gross),
                int(m.profit),
                Decimal(m.margin) if m.margin else None,
            )
    elif isinstance(r, Tracking):
        out.row(
            "Comparison",
            "Period",
            "Expected profit",
            "Compared profit",
            "Profit effect",
            "Margin movement (pp)",
            *(g + " effect" for g in GROUPS),
        )
        for table in [r.monthly, r.ytd]:
            for label, rows in table.items():
                for x in rows:
                    out.row(
                        label,
                        x.expected.month,
                        int(x.expected.profit),
                        int(x.observed.profit),
                        int(x.gap),
                        Decimal(x.points) if x.points else None,
                        *(int(x.effects[g]) for g in GROUPS),
                    )
    elif isinstance(r, Schedule):
        out.row("From", "Through", "Opening", "Receipts", "Payments", "Closing", "Low", "Low date")
        for w in r.weeks:
            out.row(
                w.day,
                w.end,
                int(w.opening),
                int(w.receipts),
                int(w.payments),
                int(w.closing),
                int(w.low),
                w.low_day,
            )
        out.row("Date", "Event", "Signed movement", "Estimate", "Source")
        for flow in r.flows:
            out.row(flow.day, flow.label, int(flow.signed), flow.estimated, flow.source)
    elif isinstance(r, MixReport):
        out.row(
            "Item",
            "Net portions",
            "Net sales",
            "Estimated",
            "Ingredients",
            "Packaging",
            "Contribution",
        )
        for sale in r.rows:
            out.row(
                sale.item,
                Decimal(sale.quantity),
                number(sale.revenue),
                sale.estimated,
                number(sale.food),
                number(sale.packaging),
                number(sale.contribution),
            )
    elif isinstance(r, Dish):
        out.row("Dish", "Net price", "Ingredients", "Packaging", "Contribution")
        out.row(r.name, int(r.price), number(r.food), int(r.packaging), number(r.contribution))
    elif isinstance(r, Repriced):
        out.row("Dish", "Previous food", "New food", "Contribution change", "Period change")
        for change in r.impacts:
            out.row(
                change.after.name,
                number(change.before.food),
                number(change.after.food),
                number(change.change),
                number(change.period_change),
            )
    out.row("Snapshot field", "Value")

    def write(path: str, value: Any) -> None:
        if isinstance(value, dict):
            for name, child in sorted(value.items()):
                write(path + "." + name, child)
        elif isinstance(value, list):
            for n, child in enumerate(value):
                write(f"{path}[{n}]", child)
        else:
            # All free text goes through the same spreadsheet formula guard as statement exports.
            out.row(path, value)

    write(v.inputs.kind, v.model_dump(mode="json"))


def number(value: str | None) -> int | None:
    return int(value) if value is not None else None
