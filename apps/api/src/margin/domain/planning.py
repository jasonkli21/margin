"""Planning v1. All monetary intermediates are in cents, including fractional cents."""

from calendar import monthrange
from collections import Counter
from decimal import ROUND_HALF_UP, localcontext
from decimal import Decimal as D
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, Field, field_validator

from .statements import (
    BELOW,
    COSTS,
    SALES,
    Basis,
    Inputs,
    Model,
    Month,
    Totals,
    direction,
    percent,
)

ENGINE = "planning-1.0.1"


class InvalidPlan(ValueError):
    """Only static, owner-safe diagnostics may cross the application boundary."""


def canonical(value: str) -> str:
    return format(D(value).normalize(), "f") if D(value) else "0"


Amount = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,14})$")]
Change = Annotated[str, Field(pattern=r"^-?(0|[1-9][0-9]{0,14})$"), AfterValidator(canonical)]
Factor = Annotated[str, Field(pattern=r"^[0-9]{1,3}(\.[0-9]{1,8})?$"), AfterValidator(canonical)]
Driver = Literal["fixed", "sales", "volume", "mixed_sales", "mixed_volume", "retain", "remove"]


class Component(Model):
    ref: str
    label: str
    key: str
    category: str
    matchable: bool
    # Preserve the exact response shape for receipts from planning 1.0.0.
    origin: Literal["csv", "manual", "rule", "adjustment"] | None = Field(
        None, exclude_if=lambda v: v is None
    )
    rule_id: UUID | None = Field(None, exclude_if=lambda v: v is None)
    adjustment: bool
    cents: str
    suggestion: Driver | None
    reason: str


class Baseline(Model):
    revision: UUID
    sequence: int
    month: Month
    location: UUID
    zone: str
    basis: Basis
    imported: bool
    engine: str
    totals: Totals
    sales: list[Component]
    costs: list[Component]
    warnings: list[str]


def baseline(
    revision: UUID,
    sequence: int,
    month: str,
    location: UUID,
    zone: str,
    engine: str,
    imported: bool,
    inputs: Inputs,
    normalized: list[str | None],
    totals: Totals,
    warnings: list[str],
) -> Baseline:
    if engine != "1.0.0":
        raise InvalidPlan("This statement engine needs a planning adapter.")
    mismatch = "Operating lines do not reconcile to the published statement. Review the source."
    if len(inputs.lines) != len(normalized):
        raise InvalidPlan(mismatch)
    sales: list[Component] = []
    costs: list[Component] = []
    by_category: Counter[str] = Counter()
    keys = Counter(k for row in inputs.lines for k in {row.key, row.source_key} if k)
    for i, (line, amount) in enumerate(zip(inputs.lines, normalized, strict=True)):
        cat = line.category
        if not line.included or cat in BELOW:
            continue
        if not cat or amount is None:
            raise InvalidPlan(mismatch)
        if line.subtotal:
            if int(amount):
                raise InvalidPlan(
                    "An included operating subtotal cannot be modeled. Review the statement and publish a correction."
                )
            continue
        by_category[cat] += int(amount)
        adjustment = line.origin == "adjustment"
        suggestion: Driver | None = None
        reason = "Included in net sales."
        if cat not in SALES:
            if int(amount) < 0:
                reason = "Credit. Keep it fixed or remove it as a one-time benefit."
            elif cat == "cogs":
                suggestion, reason = "volume", "Ingredients usually follow orders."
            elif cat == "other" and any(
                s in line.label.lower()
                for s in ("processing", "commission", "merchant fee", "delivery")
            ):
                suggestion, reason = "sales", "Check whether this fee is a percentage of sales."
            else:
                suggestion, reason = (
                    "fixed",
                    "Assumes this bill stays level within current capacity.",
                )
        (sales if cat in SALES else costs).append(
            Component(
                ref=f"{revision}:{i}:{'adjustment' if adjustment else 'source'}",
                label=line.label,
                key=line.key,
                category=cat,
                origin=line.origin,
                rule_id=line.rule_id,
                matchable=bool(
                    line.key
                    and keys[line.key] == 1
                    and not adjustment
                    and (line.origin != "csv" or line.source_key == line.key)
                ),
                adjustment=adjustment,
                cents=amount,
                suggestion=suggestion,
                reason=reason,
            )
        )
    if any(totals.amounts.get(k) != str(by_category[k]) for k in SALES | COSTS):
        raise InvalidPlan(mismatch)
    s = sum(int(c.cents) * direction(c.category) for c in sales)
    cost = sum(int(c.cents) for c in costs)
    if any(
        totals.amounts.get(k) != str(v)
        for k, v in {"net_sales": s, "costs": cost, "profit": s - cost}.items()
    ):
        raise InvalidPlan(mismatch)
    notes = list(warnings)
    if not imported:
        notes.append("Self-reported statement. Verify amounts against your books.")
    if inputs.basis == "unknown":
        notes.append("Unknown reporting basis. Historical comparison is unavailable.")
    return Baseline(
        revision=revision,
        sequence=sequence,
        month=month,
        location=location,
        zone=zone,
        basis=inputs.basis,
        imported=imported,
        engine=engine,
        totals=totals,
        sales=sales,
        costs=costs,
        warnings=notes,
    )


class Assumptions(Model):
    baseline_revision_id: UUID
    open_days: int | None = Field(None, strict=True, ge=0, le=31)
    average_check_cents: Amount | None = None
    capacity: int | None = Field(None, strict=True, gt=0, le=1000000)
    staffing_threshold: int | None = Field(None, strict=True, gt=0, le=1000000)


def check_calendar(a: Assumptions, month: Month) -> None:
    year, number = map(int, month.split("-"))
    if a.open_days and a.open_days > monthrange(year, number)[1]:
        raise InvalidPlan("Open days cannot exceed the days in the target month.")


class Incremental(Assumptions):
    mode: Literal["incremental"]
    new_sales_cents: Amount
    fixed_change_cents: Amount
    contribution_rate: Factor
    lost_contribution_cents: Amount | None = None

    @field_validator("contribution_rate")
    @classmethod
    def bounded(cls, value: str) -> str:
        if D(value) > 1:
            raise ValueError("Use a fraction between zero and one.")
        return value


class Allocation(Model):
    ref: str = Field(max_length=64)
    driver: Driver
    fixed_cents: Amount | None = None
    multiplier: Factor = "1"
    change_cents: Change = "0"


class FullMonth(Assumptions):
    mode: Literal["full"]
    confirmed: Literal[True]
    price: Factor = "1"
    volume: Factor = "1"
    added_fixed_cents: Amount = "0"
    desired_profit_cents: Amount | None = None
    lines: list[Allocation] = Field(max_length=2200)

    @field_validator("confirmed", mode="before")
    @classmethod
    def confirm(cls, value: object) -> Literal[True]:
        if value is not True:
            raise ValueError("Explicit confirmation required.")
        return True

    @field_validator("lines")
    @classmethod
    def ordered(cls, lines: list[Allocation]) -> list[Allocation]:
        return sorted(lines, key=lambda item: item.ref)


Scenario = Annotated[FullMonth | Incremental, Field(discriminator="mode")]


class Target(Model):
    sales_cents: str | None = None
    daily_cents: str | None = None
    checks_per_day: str | None = None
    whole_checks: str | None = None
    reasons: list[str]


class EffectLine(Model):
    ref: str
    projected_cents: str
    impact_cents: str


class Projection(Model):
    sales_cents: str
    costs_cents: str
    profit_cents: str
    profit_delta_cents: str
    sales_delta_cents: str
    costs_delta_cents: str
    margin: str | None
    points: str | None
    contribution_percent: str | None
    fixed_cents: str
    variable_cents: str
    required: Target
    target: Target | None
    effects: list[EffectLine]
    warnings: list[str]


def cents(n: D) -> int:
    return int(n.to_integral_value(rounding=ROUND_HALF_UP))


def ceiling(n: D, d: D) -> str:
    # Divide only once at each precision. Even a repeating rate can land exactly on a cent.
    whole, remainder = divmod(n, d)
    return str(int(whole) + int(bool(remainder)))


def target(a: Assumptions, n: D, d: D, reason: str | None) -> Target:
    if reason or d <= 0 or n < 0:
        return Target(
            reasons=[
                reason
                or (
                    "Contribution must be positive to cover costs."
                    if d <= 0
                    else "Fixed credits already exceed the amount to cover."
                )
            ]
        )
    sales = ceiling(n, d)
    if not a.open_days:
        return Target(sales_cents=sales, reasons=["Enter positive open days for daily targets."])
    divisor = d * a.open_days
    daily = ceiling(n, divisor)
    if not int(a.average_check_cents or 0):
        return Target(
            sales_cents=sales,
            daily_cents=daily,
            reasons=["Enter a positive planned net check for check targets."],
        )
    divisor *= D(a.average_check_cents or "0")
    whole = ceiling(n, divisor)
    reasons = []
    if a.capacity and int(whole) > a.capacity:
        reasons.append("Above daily capacity. This target is outside your stated limit.")
    if a.staffing_threshold and int(whole) > a.staffing_threshold:
        reasons.append("Above the staffing threshold. Recalculate with the next staffing cost.")
    return Target(
        sales_cents=sales,
        daily_cents=daily,
        checks_per_day=format(n / divisor, "f"),
        whole_checks=whole,
        reasons=reasons,
    )


def split(line: Component, edit: Allocation) -> tuple[D, D, D]:
    amount = D(line.cents)
    driver = edit.driver
    mixed = driver.startswith("mixed")
    if mixed != (edit.fixed_cents is not None):
        raise InvalidPlan("Enter a fixed part only for mixed costs.")
    if amount < 0:
        if driver not in ("retain", "remove") or edit.multiplier != "1" or edit.change_cents != "0":
            raise InvalidPlan("Choose whether to retain or remove each credit without other edits.")
        return (amount if driver == "retain" else D(0)), D(0), D(0)
    if driver in ("retain", "remove"):
        raise InvalidPlan("Only credits can be retained or removed.")
    fixed = amount if driver == "fixed" else D(edit.fixed_cents or "0")
    if mixed and not 0 < fixed < amount:
        raise InvalidPlan("A mixed fixed part must be positive and less than the bill.")
    variable = (amount - fixed) * D(edit.multiplier)
    fixed = fixed * D(edit.multiplier) + D(edit.change_cents)
    if fixed < 0:
        raise InvalidPlan("A fixed change cannot bring the fixed part below zero.")
    return (
        fixed,
        variable if driver.endswith("volume") else D(0),
        variable if driver.endswith("sales") else D(0),
    )


def project(base: Baseline, a: Scenario) -> Projection:
    with localcontext() as ctx:
        ctx.prec = 80
        return _project(base, a)


def _project(base: Baseline, a: Scenario) -> Projection:
    if base.revision != a.baseline_revision_id:
        raise InvalidPlan("Select the referenced published revision.")
    s = int(base.totals.amounts["net_sales"])
    profit = int(base.totals.amounts["profit"])
    notes = list(base.warnings)
    effects: list[EffectLine] = []
    desired = None
    rate: D | None
    if isinstance(a, Incremental):
        rate = D(a.contribution_rate)
        extra = int(a.new_sales_cents)
        sales = s + extra
        fixed = D(a.fixed_change_cents)
        displayed_fixed = int(fixed)
        lost = int(a.lost_contribution_cents or 0)
        variable = extra - cents(extra * rate)
        costs = s - profit + int(fixed) + lost + variable
        required = target(a, fixed + lost, rate, None)
    else:
        if len(a.lines) != len(base.costs) or {l.ref for l in a.lines} != {
            c.ref for c in base.costs
        }:
            raise InvalidPlan("Confirm every cost once for this revision.")
        edits = {e.ref: e for e in a.lines}
        p, q = D(a.price), D(a.volume)
        sales = cents(s * p * q)
        fixed = D(a.added_fixed_cents)
        costs = displayed_fixed = int(fixed)
        volume = linked = D(0)
        for line in base.costs:
            try:
                f, v, r = split(line, edits[line.ref])
            except InvalidPlan as exc:
                raise InvalidPlan(f"Cost line {len(effects) + 1} · {exc}") from exc
            projected = cents(f + v * q + r * q * p)
            effects.append(
                EffectLine(
                    ref=line.ref,
                    projected_cents=str(projected),
                    impact_cents=str(int(line.cents) - projected),
                )
            )
            costs += projected
            # Assign each rounded line's remainder to its variable part. Summing
            # rounded fixed lines separately keeps all-fixed models fully fixed.
            displayed_fixed += cents(f)
            fixed += f
            volume += v
            linked += r
        variable = costs - displayed_fixed
        # Contribution as a rational number avoids rounding a rate before ceiling.
        scale = s * p
        numerator = scale - volume - linked * p
        reason = (
            "Published sales must be positive."
            if s <= 0
            else "Price must be positive."
            if not p
            else None
        )
        rate = numerator / scale if scale > 0 else None
        required = target(a, fixed * scale, numerator, reason)
        if a.desired_profit_cents is not None:
            desired = target(a, (fixed + D(a.desired_profit_cents)) * scale, numerator, reason)
        notes.append(
            "Assumes constant sales mix and current staffing range. Targets use unrounded costs. Rounded bills can shift profit by cents."
        )
    planned_volume_sales = sales - s if isinstance(a, Incremental) else sales
    check = int(a.average_check_cents or 0)
    if a.open_days and check and planned_volume_sales > 0:
        daily_checks = ceiling(D(planned_volume_sales), D(a.open_days * check))
        if a.capacity and int(daily_checks) > a.capacity:
            notes.append("Your sales estimate exceeds daily capacity.")
        if a.staffing_threshold and int(daily_checks) > a.staffing_threshold:
            notes.append(
                "Your sales estimate requires another staffing step. Update payroll before relying on this result."
            )
    elif (a.capacity or a.staffing_threshold) and not (a.open_days and check):
        notes.append("Provide open days and a planned net check to evaluate capacity.")
    planned = sales - costs
    margin = percent(planned, sales)
    if margin is None:
        notes.append("Margin needs positive planned sales.")
    return Projection(
        sales_cents=str(sales),
        costs_cents=str(costs),
        profit_cents=str(planned),
        profit_delta_cents=str(planned - profit),
        sales_delta_cents=str(sales - s),
        costs_delta_cents=str(costs - (s - profit)),
        margin=margin,
        points=percent(planned * s - profit * sales, sales * s) if s > 0 else None,
        contribution_percent=str(rate * 100) if rate is not None else None,
        fixed_cents=str(displayed_fixed),
        variable_cents=str(variable),
        required=required,
        target=desired,
        effects=effects,
        warnings=notes,
    )
