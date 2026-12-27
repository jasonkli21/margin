"""Observation rules. Thresholds are product defaults, never causal claims."""

from decimal import Decimal as D
from statistics import median
from uuid import UUID

from .forecast import GROUPS, Closed, MonthResult, cents, shift
from .statements import Model

EXPENSE_INCREASE = D("0.20")
MATERIAL = 25000
SHARE_POINTS = 2


class Insight(Model):
    engine: str = "insights-1.0.1"
    code: str
    period: str
    observation: str
    threshold: str
    impact: str
    action: str
    sources: list[UUID]
    target: UUID | None = None
    section: str | None = None


def expense(current: int, history: list[int]) -> tuple[str, str] | None:
    if len(history) < 4:
        return None
    base = median([D(v) for v in history])
    delta = current - base
    if base < 0 or delta < MATERIAL or delta < base * EXPENSE_INCREASE:
        return None
    return cents(delta), (
        "new expense against zero median" if not base else f"{delta * 100 / base:.1f}% above median"
    )


def signals(
    now: Closed, history: dict[str, Closed], budget: tuple[UUID, MonthResult] | None
) -> list[Insight]:
    items = []
    if budget:
        ref, row = budget
        gap = int(now.profit) - int(row.profit)
        if abs(gap) >= MATERIAL:
            items.append(
                Insight(
                    code="budget",
                    period=now.month,
                    observation="Operating profit vs budget",
                    threshold="Absolute gap ≥ $250",
                    impact=str(gap),
                    action="Inspect budget",
                    sources=[now.revision, ref],
                    target=ref,
                )
            )
    recent = sorted((v for v in history.values() if v.month < now.month), key=lambda r: r.month)[
        -6:
    ]
    for g in GROUPS[1:]:
        amount = int(now.lines[g])
        anomaly = expense(amount, [int(r.lines[g]) for r in recent])
        label = {"cogs": "Food and goods", "labor": "Loaded labor"}.get(g, g.capitalize())
        if anomaly:
            delta, message = anomaly
            items.append(
                Insight(
                    code="expense." + g,
                    period=now.month,
                    observation=f"{label} · {message}",
                    threshold=f"≥20% and ≥$250 vs {', '.join(r.month for r in recent)}",
                    impact=delta,
                    action="Review statement",
                    sources=[now.revision] + [r.revision for r in recent],
                )
            )
        elif (
            now.month > "1000-01"
            and g in ("labor", "cogs")
            and (past := history.get(shift(now.month, -1)))
        ):
            s, t = int(now.lines["sales"]), int(past.lines["sales"])
            if min(s, t) > 0:
                numerator = amount * t - int(past.lines[g]) * s
                if numerator * 100 >= SHARE_POINTS * s * t:
                    excess = D(numerator) / t
                    points = D(numerator * 100) / (s * t)
                    items.append(
                        Insight(
                            code="share." + g,
                            period=now.month,
                            observation=f"{label} share up {points:.2f} points · excess at current sales",
                            threshold="≥2 points vs " + past.month,
                            impact=cents(excess),
                            action="Review statement",
                            sources=[now.revision, past.revision],
                        )
                    )
    return items


def liquidity(ref: UUID, gap: str, below: str) -> Insight | None:
    if int(gap) <= 0:
        return None
    return Insight(
        code="reserve",
        period=below,
        observation="Cash below reserve · largest gap",
        threshold="Any closing or opening shortfall",
        impact=gap,
        action="Review payments",
        sources=[ref],
        target=ref,
    )


def supplier(
    ref: UUID, recipe: UUID, name: str, quantity: str, day: str, kind: str, change: str | None
) -> Insight | None:
    if not change or int(change) >= 0:
        return None
    return Insight(
        code="supplier",
        period=day,
        section=kind,
        observation=f"{name} · supplier cost increase at {quantity} servings",
        threshold="Any contribution decrease",
        impact=change,
        action="Inspect price change",
        sources=[ref, recipe],
        target=ref,
    )


def priority(item: Insight) -> tuple[bool, int, str]:
    return item.code != "reserve", -abs(int(item.impact)), item.code
