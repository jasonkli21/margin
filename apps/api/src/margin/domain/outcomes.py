"""Compare frozen amounts. References only have meaning inside one plan."""

from collections import Counter
from datetime import datetime
from decimal import localcontext
from uuid import UUID

from pydantic import Field

from .planning import Baseline, Component, FullMonth, InvalidPlan, Projection, Scenario, baseline
from .statements import CATEGORIES, COSTS, Inputs, Model, Totals, percent


class Expectation(Model):
    baseline: Baseline
    inputs: Scenario
    result: Projection
    engine_version: str


class Actual(Model):
    revision: UUID
    sequence: int
    published_at: datetime
    first_published_at: datetime | None = None
    month: str
    location: UUID
    zone: str
    basis: str
    engine: str
    imported: bool
    totals: Totals
    warnings: list[str]


class Variance(Model):
    label: str
    planned: str
    reported: str
    difference: str
    impact: str
    allowance: bool = Field(default=False, exclude_if=lambda value: not value)


class Outcome(Model):
    engine: str = "outcome-1.0.1"
    actual: Actual
    blocked: str | None = None
    summary: list[Variance] = Field(default_factory=list)
    effects: list[Variance] = Field(default_factory=list)
    matched_costs: list[Variance] = Field(default_factory=list)
    baseline_change: str | None = None
    planned_margin: str | None = None
    reported_margin: str | None = None
    points: str | None = None
    warnings: list[str]


def variance(label: str, planned: int, reported: int, cost: bool = False) -> Variance:
    delta = reported - planned
    return Variance(
        label=label,
        planned=str(planned),
        reported=str(reported),
        difference=str(delta),
        impact=str(-delta if cost else delta),
    )


def bridge(plan: Expectation, actual: Actual, sales: Variance, gap: int) -> list[Variance]:
    assert isinstance(plan.inputs, FullMonth)
    components = {c.ref: c for c in plan.baseline.costs}
    lines = plan.result.effects
    if (
        len(components) != len(plan.baseline.costs)
        or len(plan.inputs.lines) != len(components)
        or {allocation.ref for allocation in plan.inputs.lines} != components.keys()
        or len(lines) != len(components)
        or {line.ref for line in lines} != components.keys()
    ):
        return []
    # A legacy plan can reconcile in aggregate while omitting offsetting
    # subtotals in different categories. Its summary is still usable.
    original: Counter[str] = Counter()
    for cost in components.values():
        original[cost.category] += int(cost.cents)
    if any(
        plan.baseline.totals.amounts.get(k) != str(original[k]) or k not in actual.totals.amounts
        for k in COSTS
    ):
        return []
    planned: Counter[str] = Counter()
    for line in lines:
        component = components[line.ref]
        if component.category not in COSTS or int(component.cents) - int(
            line.projected_cents
        ) != int(line.impact_cents):
            return []
        planned[component.category] += int(line.projected_cents)
    extra = int(plan.inputs.added_fixed_cents)
    if sum(planned.values()) + extra != int(plan.result.costs_cents):
        return []
    rows = [sales]
    for cat in sorted(COSTS):
        amount = int(actual.totals.amounts[cat])
        if amount or planned[cat]:
            rows.append(variance(CATEGORIES[cat], planned[cat], amount, True))
    if extra:
        # No reported category is assigned to the fixed step. All actual costs
        # are already included above, so release the planned allowance once.
        rows.append(
            variance("Unallocated planned fixed cost", extra, 0, True).model_copy(
                update={"allowance": True}
            )
        )
    if sum(int(row.impact) for row in rows) != gap:
        return []
    return sorted(rows, key=lambda row: -abs(int(row.impact)))


def matches(plan: Expectation, costs: list[Component]) -> list[Variance]:
    # Only show a subset of the bridge. Never add these effects a second time.
    original_keys = Counter(c.key for c in [*plan.baseline.sales, *plan.baseline.costs])
    reported = {c.key: c for c in costs if c.matchable}
    by_ref = {line.ref: int(line.projected_cents) for line in plan.result.effects}
    rows = []
    for old in plan.baseline.costs:
        new = reported.get(old.key)
        if (
            new
            and old.matchable
            and original_keys[old.key] == 1
            and old.key
            and old.origin in ("manual", "rule", "csv")
            and old.origin == new.origin
            and old.category == new.category
            and old.label == new.label
            and (old.origin != "rule" or (old.rule_id and old.rule_id == new.rule_id))
            and (int(old.cents) < 0) == (int(new.cents) < 0) == (by_ref[old.ref] < 0)
        ):
            rows.append(variance(f"{old.label} · {old.key}", by_ref[old.ref], int(new.cents), True))
    return rows


def compare(
    plan: Expectation,
    target_month: str,
    saved_at: datetime,
    actual: Actual,
    inputs: Inputs | None = None,
    normalized: list[str | None] | None = None,
) -> Outcome:
    base = plan.baseline
    result = plan.result
    warnings = list(dict.fromkeys([*result.warnings, *actual.warnings]))
    if saved_at >= (actual.first_published_at or actual.published_at):
        warnings.append(
            "Retrospective comparison. This version was saved after the target month was first published."
        )
    if (
        actual.month != target_month
        or actual.location != base.location
        or actual.zone != base.zone
        or actual.engine != base.engine
        or actual.basis == "unknown"
        or actual.basis != base.basis
    ):
        return Outcome(
            actual=actual,
            blocked="Use the target month, same location, time zone, statement engine and matching known reporting basis.",
            warnings=warnings,
        )
    amounts = actual.totals.amounts
    s, c, p = map(int, (result.sales_cents, result.costs_cents, result.profit_cents))
    rs, rc, rp = (int(amounts[k]) for k in ("net_sales", "costs", "profit"))
    baseline_profit = int(base.totals.amounts["profit"])
    baseline_sales = int(base.totals.amounts["net_sales"])
    baseline_costs = int(base.totals.amounts["costs"])
    if (
        base.revision != plan.inputs.baseline_revision_id
        or baseline_sales - baseline_costs != baseline_profit
        or s - c != p
        or rs - rc != rp
        or p - baseline_profit != int(result.profit_delta_cents)
        or s - baseline_sales != int(result.sales_delta_cents)
        or c - baseline_costs != int(result.costs_delta_cents)
    ):
        return Outcome(
            actual=actual,
            blocked="Inconsistent stored totals. Investigate before reviewing.",
            warnings=warnings,
        )
    gap = rp - p
    summary = [variance("Operating profit", p, rp)]
    effects: list[Variance] = []
    matched: list[Variance] = []
    full = isinstance(plan.inputs, FullMonth)
    if isinstance(plan.inputs, FullMonth):
        sales = variance("Net sales", s, rs)
        summary.extend([sales, variance("Operating costs", c, rc, True)])
        effects = bridge(plan, actual, sales, gap)
        if int(plan.inputs.added_fixed_cents):
            warnings.append(
                "The planned fixed allowance has no assigned category. Reported expenses are included in their own categories. The allowance is not evidence of savings."
            )
        if effects and inputs is not None and normalized is not None:
            try:
                source = baseline(
                    actual.revision,
                    actual.sequence,
                    actual.month,
                    actual.location,
                    actual.zone,
                    actual.engine,
                    actual.imported,
                    inputs,
                    normalized,
                    actual.totals,
                    actual.warnings,
                )
            except InvalidPlan:
                effects = []
            else:
                matched = matches(plan, source.costs)
        if not effects:
            warnings.append(
                "Detail unavailable. Frozen lines do not reconcile. Investigate the source snapshots."
            )
        if s <= 0 or rs <= 0:
            warnings.append("Margin movement requires positive sales in both months.")
    else:
        warnings.append(
            "The monthly statement cannot isolate the realized contribution or return of this decision."
        )
    warnings.append("Other changes during the month may have contributed.")
    with localcontext() as ctx:
        ctx.prec = 80
        return Outcome(
            actual=actual,
            summary=summary,
            effects=effects,
            matched_costs=matched,
            planned_margin=percent(p, s) if full else None,
            reported_margin=percent(rp, rs) if full else None,
            points=percent(rp * s - p * rs, s * rs) if full and s > 0 and rs > 0 else None,
            baseline_change=str(rp - baseline_profit),
            warnings=warnings,
        )
