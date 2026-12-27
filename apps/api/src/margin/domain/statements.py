"""Pure actuals engine. JSON money is always signed, integral cents as text."""

import re
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, localcontext
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


def calendar_day(value: object) -> object:
    # Pydantic also accepts seconds since epoch. Financial dates are local days.
    if (
        type(value) is date
        or isinstance(value, str)
        and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value)
    ):
        return value
    raise ValueError("Use an ISO calendar date.")


CalendarDay = Annotated[date, BeforeValidator(calendar_day)]
ENGINE = "1.0.0"
Basis = Literal["cash", "accrual", "unknown"]
Month = Annotated[str, Field(pattern=r"^[1-9][0-9]{3}-(0[1-9]|1[0-2])$")]
Cents = Annotated[str, Field(pattern=r"^-?(0|[1-9][0-9]{0,14})$")]
# A source control can sum 2,000 individually valid 15-digit lines.
Control = Annotated[str, Field(pattern=r"^-?(0|[1-9][0-9]{0,18})$")]
Label = Annotated[str, Field(max_length=160, pattern=r"^[^\x00-\x1f]*$")]
Key = Annotated[str, Field(max_length=64, pattern=r"^[^\x00-\x1f]*$")]
Convention = Literal["magnitudes", "signed"]
Category = Literal[
    "sales",
    "discounts",
    "cogs",
    "labor",
    "employer",
    "owner",
    "occupancy",
    "utilities",
    "other",
    "depreciation",
    "income",
    "interest",
    "nonoperating",
    "tax",
]
CATEGORIES: dict[str, str] = {
    "sales": "Operating sales",
    "discounts": "Returns & discounts",
    "cogs": "Cost of goods sold",
    "labor": "Wages & salaries",
    "employer": "Employer taxes & benefits",
    "owner": "Owner wages",
    "occupancy": "Occupancy",
    "utilities": "Utilities",
    "other": "Other operating costs",
    "depreciation": "Depreciation & amortization",
    "income": "Other income",
    "interest": "Interest",
    "nonoperating": "Nonoperating expenses",
    "tax": "Income tax",
}
COVERAGE = {
    "cogs": "Ingredients",
    "labor": "Wages",
    "employer": "Employer costs",
    "occupancy": "Rent",
    "utilities": "Utilities",
    "other": "Other expenses",
}
BELOW = {"income", "interest", "nonoperating", "tax"}
LABOR = {"labor", "employer", "owner"}
SALES = {"sales", "discounts"}
COSTS = set(CATEGORIES) - SALES - BELOW
SOURCES = {key: [key] for key in CATEGORIES}
SOURCES.update(
    net_sales=sorted(SALES),
    gross=sorted(SALES | {"cogs"}),
    loaded=sorted(LABOR),
    prime=sorted(LABOR | {"cogs"}),
    costs=sorted(COSTS),
    profit=sorted(SALES | COSTS),
    net=list(CATEGORIES),
)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, frozen=True)


class Line(Model):
    label: Label
    key: Key = ""
    source_key: Key = ""
    source: Cents | None = None
    category: Category | None = None
    included: bool = True
    reason: Label = ""
    origin: Literal["manual", "csv", "rule", "adjustment"] = "manual"
    row: int | None = None
    rule_id: UUID | None = None
    rule_version: int | None = None
    mapping_id: UUID | None = None
    reviewed: bool = False
    reclassified: bool = False
    subtotal: bool = False


class Inputs(Model):
    basis: Basis
    convention: Convention
    lines: list[Line] = Field(max_length=2200)
    coverage: dict[
        Literal["cogs", "labor", "employer", "occupancy", "utilities", "other"],
        Literal["zero", "elsewhere"],
    ] = {}
    sales_control: Control | None = None
    net_control: Control | None = None
    attested: bool = False
    net_payouts: bool = False


class Totals(Model):
    amounts: dict[str, str]
    shares: dict[str, str | None]
    margin: str | None
    unavailable: str | None


class Review(Model):
    totals: Totals
    source: Totals
    gaps: dict[str, str | None]
    normalized: list[str | None]
    # Older frozen reviews and request receipts predate this display field.
    adjustment_impacts: dict[int, str] = {}
    errors: list[str]
    flags: dict[int, list[str]]
    missing: list[str]
    warnings: list[str]


class Effect(Model):
    category: str
    delta: str
    impact: str
    points: str | None
    growth: str | None
    presence: str
    reclassified: bool


class Bridge(Model):
    share_changes: dict[str, str | None]
    changes: dict[str, str]
    effects: list[Effect]
    delta: str
    growth: str | None
    points: str | None
    sales_delta: str
    sales_growth: str | None


def direction(category: str) -> int:
    return 1 if category in ("sales", "income") else -1


def normalize(line: Line, convention: Convention) -> int | None:
    if line.source is None or not line.category or not line.included:
        return None
    factor = direction(line.category) if convention == "signed" and line.origin == "csv" else 1
    return int(line.source) * factor


def percent(n: int, d: int) -> str | None:
    return str(Decimal(n) * 100 / d) if d > 0 else None


def aggregate(data: Inputs, source_only: bool = False) -> Totals:
    values = dict.fromkeys(CATEGORIES, 0)
    for line in data.lines:
        amount = normalize(line, data.convention)
        if (
            amount is not None
            and line.category
            and not (source_only and line.origin == "adjustment")
        ):
            values[line.category] += amount
    sales = values["sales"] - values["discounts"]
    labor = sum(values[k] for k in LABOR)
    costs = sum(values[k] for k in COSTS)
    profit = sales - costs
    moved = sum(
        normalize(x, data.convention) or 0
        for x in data.lines
        if x.reclassified and x.category in LABOR and not (source_only and x.origin == "adjustment")
    )
    values.update(
        labor_in_cogs=moved,
        net_sales=sales,
        gross=sales - values["cogs"],
        loaded=labor,
        prime=values["cogs"] + labor,
        costs=costs,
        profit=profit,
        net=profit + sum(values[k] * direction(k) for k in BELOW),
    )
    return Totals(
        amounts={k: str(v) for k, v in values.items()},
        shares={k: percent(v, sales) for k, v in values.items()},
        margin=percent(profit, sales),
        unavailable=None if sales > 0 else "Net sales must be positive.",
    )


def compare(new: Totals, old: Totals, lines: list[Line], prior: list[Line]) -> Bridge:
    effects = []

    def change(k: str) -> int:
        return int(new.amounts[k]) - int(old.amounts.get(k, "0"))

    def growth(k: str) -> str | None:
        return percent(change(k), int(old.amounts.get(k, "0")))

    def points(k: str) -> str | None:
        # Cross multiply before division so nearby ratios cannot cancel out.
        s, t = int(new.amounts["net_sales"]), int(old.amounts["net_sales"])
        if min(s, t) <= 0 or k not in old.amounts:
            return None
        with localcontext() as ctx:
            ctx.prec = 80
            return percent(int(new.amounts[k]) * t - int(old.amounts[k]) * s, s * t)

    current = {x.category for x in lines if x.included}
    previous = {x.category for x in prior if x.included}

    def assignments(rows: list[Line]) -> dict[str, set[str]]:
        result: dict[str, set[str]] = defaultdict(set)
        for row in rows:
            if row.included and row.key and row.category:
                result[row.key].add(row.category)
        return result

    before, after = assignments(prior), assignments(lines)
    moved = {
        c
        for key in before.keys() & after.keys()
        if before[key] != after[key]
        for c in before[key] ^ after[key]
    }
    for k in CATEGORIES:
        if k in BELOW or k not in current | previous:
            continue
        effects.append(
            Effect(
                category=k,
                delta=str(change(k)),
                impact=str(change(k) * direction(k)),
                growth=growth(k),
                points=points(k),
                presence="New" if k not in previous else "Removed" if k not in current else "",
                reclassified=k in moved
                or any(x.included and x.reclassified and x.category == k for x in lines),
            )
        )
    return Bridge(
        share_changes={k: points(k) for k in new.shares},
        changes={k: str(change(k)) for k in new.amounts},
        effects=sorted(effects, key=lambda x: -abs(int(x.impact))),
        delta=str(change("profit")),
        growth=growth("profit"),
        points=points("profit"),
        sales_delta=str(change("net_sales")),
        sales_growth=growth("net_sales"),
    )


def review(data: Inputs, imported: bool, extra: dict[int, list[str]] | None = None) -> Review:
    flags: dict[int, list[str]] = defaultdict(list)
    errors: list[str] = []
    warnings = []
    keys = Counter(k for x in data.lines for k in {x.key, x.source_key} if k)
    similar = Counter((x.label.casefold(), x.source) for x in data.lines)
    counts: Counter[str | None] = Counter(x.category for x in data.lines if x.included)
    source_counts: Counter[str | None] = Counter(
        x.category for x in data.lines if x.included and x.origin != "adjustment"
    )
    impacts = {}
    normalized = []
    for i, line in enumerate(data.lines):
        amount = normalize(line, data.convention)
        normalized.append(None if amount is None else str(amount))
        if line.origin == "adjustment" and amount is not None and line.category:
            impacts[i] = str(amount * direction(line.category))
        issues = []
        if line.reclassified and line.category not in LABOR:
            issues.append("Use a labor category for reclassified wages")
        if not line.label:
            issues.append("Enter an account label")
        if not line.included and not line.reason:
            issues.append("Explain the exclusion")
        if line.included:
            if line.source is None:
                issues.append("Enter an amount or exclude this row")
            if not line.category:
                issues.append("Choose a category")
            if line.origin == "adjustment" and not line.reason:
                issues.append("Explain the adjustment")
            if line.origin == "rule":
                flags[i].append("Recurring suggestion")
            if keys[line.key] > 1 or keys[line.source_key] > 1:
                flags[i].append("Repeated key")
            if similar[line.label.casefold(), line.source] > 1:
                flags[i].append("Similar rows")
            if amount is not None and amount < 0:
                flags[i].append("Reversal — check sign")
            if line.subtotal or re.search(
                r"\b(subtotal|total|gross profit|net (income|profit|sales)|operating profit)\b",
                line.label,
                re.IGNORECASE,
            ):
                flags[i].append("Possible total")
                # Adjustments bridge from source totals. They are not components
                # of those totals in the original statement.
                components = counts if line.origin == "adjustment" else source_counts
                if (
                    components[line.category] > 1
                    or (line.category in LABOR and sum(components[k] for k in LABOR) > 1)
                    or (line.category in SALES and components["discounts"] and components["sales"])
                    or re.search(
                        r"\b(gross profit|net (income|profit)|operating profit|total expenses)\b",
                        line.label,
                        re.IGNORECASE,
                    )
                ):
                    issues.append("Exclude the total or its components")
            if extra:
                flags[i].extend(extra.get(i, []))
            if flags.get(i) and not line.reviewed:
                issues.append("Review flagged row")
        errors.extend(f"Row {i + 1} · {issue}" for issue in issues)
    if any(counts[k] for k in data.coverage):
        errors.append("Remove coverage declarations for groups already included.")
    if not counts["sales"]:
        errors.append("Include operating sales, even when zero.")
    elif imported and not any(
        x.included and x.origin == "csv" and x.category == "sales" for x in data.lines
    ):
        errors.append("Include a CSV operating sales row, even when zero, before adjustments.")
    missing = [k for k in COVERAGE if not counts[k] and k not in data.coverage]
    if missing:
        errors.append("Confirm coverage for " + ", ".join(COVERAGE[k] for k in missing) + ".")
    if not data.attested:
        errors.append("Confirm included amounts and omissions.")
    if not imported and data.convention != "magnitudes":
        errors.append("Use positive expense amounts for manual entry.")
    if data.basis == "unknown":
        warnings.append("Unknown basis disables comparisons.")
    if data.net_payouts:
        warnings.append("Net payouts only. Gross channel economics unavailable.")
    source = aggregate(data, True)
    gaps = {}
    for key, control in (("net_sales", data.sales_control), ("net", data.net_control)):
        gaps[key] = None if control is None else str(int(source.amounts[key]) - int(control))
        if (imported and control is None) or gaps[key] not in (None, "0"):
            errors.append(
                ("Net sales" if key == "net_sales" else "Bottom line")
                + " control must match exactly."
            )
    return Review(
        totals=aggregate(data),
        source=source,
        gaps=gaps,
        normalized=normalized,
        adjustment_impacts=impacts,
        errors=errors,
        flags=dict(flags),
        missing=missing,
        warnings=warnings,
    )
