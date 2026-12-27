"""Operating projections and aligned comparisons. No inference from gaps."""

from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from .outcomes import variance as profit_effect
from .statements import Cents, Label, Model, Month, percent

type Group = Literal["sales", "cogs", "labor", "occupancy", "other", "depreciation"]
GROUPS: tuple[Group, ...] = ("sales", "cogs", "labor", "occupancy", "other", "depreciation")
type Accounting = Literal["cash", "accrual"]
type Rate = Annotated[str, Field(pattern=r"^-?[0-9]{1,3}(\.[0-9]{1,8})?$")]
type Name = Annotated[Label, Field(min_length=1)]


def cents(x: Decimal) -> str:
    return str(int(x.to_integral_value(rounding=ROUND_HALF_UP)))


def shift(month: str, n: int) -> str:
    y, m = map(int, month.split("-"))
    years, index = divmod(m - 1 + n, 12)
    if not 1000 <= y + years <= 9999:
        raise ValueError("Choose a month further from the calendar boundary.")
    return f"{y + years:04}-{index + 1:02}"


class MonthResult(Model):
    month: str
    lines: dict[str, str]
    gross: str
    profit: str
    margin: str | None


class Closed(MonthResult):
    revision: UUID
    sequence: int
    basis: str
    zone: str
    engine: str


def period(month: str, lines: dict[str, str]) -> MonthResult:
    sales = int(lines["sales"])
    profit = sales - sum(int(lines[k]) for k in GROUPS[1:])
    return MonthResult(
        month=month,
        lines=lines,
        gross=str(sales - int(lines["cogs"])),
        profit=str(profit),
        margin=percent(profit, sales),
    )


def actual(amounts: dict[str, str], month: str) -> MonthResult:
    lines: dict[str, str] = {k: amounts[k] for k in GROUPS}
    lines.update(
        sales=amounts["net_sales"],
        labor=amounts["loaded"],
        other=str(int(amounts["other"]) + int(amounts["utilities"])),
    )
    result = period(month, lines)
    if (
        result.profit != amounts["profit"]
        or result.gross != amounts["gross"]
        or int(amounts["net_sales"]) != int(amounts["sales"]) - int(amounts["discounts"])
        or int(amounts["loaded"]) != sum(int(amounts[k]) for k in ("labor", "employer", "owner"))
        or int(amounts["costs"]) != int(lines["sales"]) - int(result.profit)
    ):
        raise ValueError("Published categories do not reconcile.")
    return result


def total(rows: list[MonthResult]) -> MonthResult:
    return period("Total", {g: str(sum(int(r.lines[g]) for r in rows)) for g in GROUPS})


class Change(Model):
    group: Group
    month: Month
    mode: Literal["override", "once", "recurring"]
    amount: Cents
    additional: bool = False


class MonthlyPlan(Model):
    kind: Literal["forecast", "budget"]
    name: Name
    as_of: Month
    basis: Accounting
    method: Literal["mean", "manual", "prior", "copy"] = "mean"
    source: UUID | None = None
    provisional: bool = False
    monthly_growth: Rate = "0"
    fixed: dict[Group, Cents] = Field(default_factory=dict)
    ratios: dict[Group, Rate] = Field(default_factory=dict)
    edits: list[Change] = Field(default=[], max_length=144)


class Horizon(Model):
    kind: Literal["monthly"] = "monthly"
    engine: str = "forecast-1.0.1"
    baseline: list[Closed]
    retrospective: bool
    months: list[MonthResult]
    annual: MonthResult


def forecast(p: MonthlyPlan, history: dict[str, Closed], copy: Horizon | None = None) -> Horizon:
    months = [shift(p.as_of, n) for n in range(1, 13)]
    baseline: list[Closed] = []
    growth = Decimal(p.monthly_growth) / 100
    if (
        not -1 <= growth <= 1
        or set(p.fixed) & set(p.ratios)
        or "sales" in p.ratios
        or any(Decimal(r) < 0 for r in p.ratios.values())
    ):
        raise ValueError(
            "Use −100 to 100% growth and choose either a fixed amount or a nonnegative cost ratio per expense."
        )
    if p.method == "copy":
        if (
            not copy
            or not p.source
            or copy.months[0].month != months[0]
            or growth
            or p.fixed
            or p.ratios
        ):
            raise ValueError("Copy the same horizon without reapplying growth or costs.")
        baseline = copy.baseline
    elif p.source:
        raise ValueError("Remove the copy source before regenerating.")
    elif p.method == "manual":
        if set(p.fixed) | set(p.ratios) != set(GROUPS):
            raise ValueError(
                "Supply all six monthly amounts or cost ratios. Enter 0 for known zeros."
            )
    else:
        for n in range(12 if p.method == "prior" else 3):
            if n and baseline[0].month == "1000-01":
                break
            row = history.get(shift(p.as_of, -n))
            if not row:
                break
            baseline.insert(0, row)
        if not baseline or (p.method == "prior" and len(baseline) != 12):
            raise ValueError(
                "Insufficient consecutive statements on this basis. Try manual amounts or a different month."
            )
        if len(baseline) < 3 and not p.provisional:
            raise ValueError("Confirm the provisional baseline using fewer than three months.")
        if "sales" in p.fixed:
            raise ValueError("Use manual mode to set starting sales.")
    seen = set()
    for e in p.edits:
        key = (e.group, e.month)
        if key in seen or e.month not in months or (e.mode == "recurring" and not e.additional):
            raise ValueError(
                "Use one change per cell inside the horizon. Confirm recurring changes are additional to the baseline."
            )
        seen.add(key)
    result = []
    with localcontext() as ctx:
        ctx.prec = 160
        for i, m in enumerate(months):
            sample: list[MonthResult] = list(baseline)
            if copy:
                sample = [copy.months[i]]
            elif p.method == "prior":
                sample = [baseline[i]]
            lines: dict[str, str] = {}
            for g in GROUPS:
                divisor = 1
                if g in p.fixed:
                    amount = Decimal(p.fixed[g])
                elif g in p.ratios:
                    amount = Decimal(lines["sales"]) * Decimal(p.ratios[g]) / 100
                else:
                    amount = sum((Decimal(r.lines[g]) for r in sample), Decimal(0))
                    divisor = len(sample)
                if g == "sales":
                    amount *= (1 + growth) ** (i + 1)
                # Compound the sum before dividing to preserve exact half-cent ties.
                amount /= divisor
                for e in p.edits:
                    if e.group == g and (e.month == m or e.month < m and e.mode == "recurring"):
                        if e.mode == "override":
                            amount = Decimal(e.amount)
                            break
                        amount += Decimal(e.amount)
                lines[g] = cents(amount)
            result.append(period(m, lines))
    return Horizon(
        baseline=baseline,
        retrospective=bool(copy and copy.retrospective)
        or any(r.sequence > 1 for r in baseline)
        or any(m in history for m in months),
        months=result,
        annual=total(result),
    )


class MonthlyVariance(Model):
    expected: MonthResult
    observed: MonthResult
    effects: dict[str, str]
    gap: str
    points: str | None


def variance(expected: MonthResult, observed: MonthResult) -> MonthlyVariance:
    s, t = int(expected.lines["sales"]), int(observed.lines["sales"])
    a, b = int(expected.profit), int(observed.profit)
    effects: dict[str, str] = {
        g: profit_effect(
            g, int(expected.lines[g]), int(observed.lines[g]), cost=g != "sales"
        ).impact
        for g in GROUPS
    }
    return MonthlyVariance(
        expected=expected,
        observed=observed,
        effects=effects,
        gap=str(b - a),
        points=percent(b * s - a * t, s * t) if s > 0 and t > 0 else None,
    )


class Tracking(Model):
    kind: Literal["tracking"] = "tracking"
    engine: str = "tracking-1.0.1"
    basis: Accounting | None = None
    revisions: list[Closed]
    missing: list[str]
    uncovered: dict[str, list[str]]
    monthly: dict[str, list[MonthlyVariance]]
    ytd: dict[str, list[MonthlyVariance]]


def track(
    plans: dict[str, Horizon], history: dict[str, Closed], basis: Accounting | None = None
) -> Tracking:
    months = sorted({r.month for plan in plans.values() for r in plan.months})
    matched = [history[m] for m in months if m in history]
    monthly: dict[str, list[MonthlyVariance]] = {}
    ytd: dict[str, list[MonthlyVariance]] = {}
    pairs: list[tuple[str, dict[str, MonthResult], dict[str, MonthResult]]] = []
    sources = {k: {r.month: r for r in v.months} for k, v in plans.items()}
    for name, rows in sources.items():
        pairs.append(("Actual vs " + name, rows, dict(history)))
    if len(plans) == 2:
        pairs.append(("Forecast vs budget", sources["budget"], sources["forecast"]))
    for label, left, right in pairs:
        monthly[label] = [variance(left[m], right[m]) for m in months if m in left and m in right]
        for year in sorted({r.month[:4] for r in matched}):
            common = [
                r.month
                for r in matched
                if r.month.startswith(year)
                and r.month in left
                and r.month in right
                and all(r.month in src for src in sources.values())
            ]
            if common:
                ytd[label + " · " + year + " · " + ", ".join(common)] = [
                    variance(total([left[m] for m in common]), total([right[m] for m in common]))
                ]
    return Tracking(
        basis=basis,
        uncovered={name: [m for m in months if m not in rows] for name, rows in sources.items()},
        revisions=matched,
        missing=[m for m in months if m not in history],
        monthly=monthly,
        ytd=ytd,
    )
