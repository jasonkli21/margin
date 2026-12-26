from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from margin.adapters.csv_import import parse
from margin.domain.planning import (
    Allocation,
    FullMonth,
    Incremental,
    InvalidPlan,
    baseline,
    project,
)
from margin.domain.statements import Inputs, Line, review


def fixture(*lines):
    data = Inputs(
        basis="cash",
        convention="magnitudes",
        lines=list(lines) or parse(Path("tests/fixtures/fixture-a.csv").read_bytes(), {}),
    )
    r = review(data, False)
    return baseline(
        uuid4(), 1, "2026-01", uuid4(), "UTC", "1.0.0", True, data, r.normalized, r.totals, []
    )


def full(b, changes=None, **kw):
    return FullMonth(
        mode="full",
        baseline_revision_id=b.revision,
        confirmed=True,
        lines=[
            Allocation(
                **({"ref": x.ref, "driver": x.suggestion} | (changes or {}).get(x.label, {}))
            )
            for x in b.costs
        ],
        **kw,
    )


def line(label, cents, category="other"):
    return Line(label=label, category=category, source=str(cents))


def test_golden():
    b = fixture()
    r = project(b, full(b))
    assert (r.fixed_cents, r.variable_cents, r.profit_cents, r.margin, r.required.sales_cents) == (
        "6550000",
        "4200000",
        "1750000",
        "14",
        "9864458",
    )
    assert Decimal(r.contribution_percent) == Decimal("66.4")
    r = project(b, full(b, price="1.10", volume="0.9"))
    assert (r.sales_cents, r.profit_cents, r.variable_cents) == ("12375000", "1993250", "3831750")
    assert r.effects[0].projected_cents == "3262500"
    assert sum(int(e.projected_cents) for e in r.effects[6:8]) == 569250
    assert int(r.sales_delta_cents) + sum(int(x.impact_cents) for x in r.effects) == int(
        r.profit_delta_cents
    )
    r = project(
        b,
        full(
            b,
            {
                k: {"multiplier": v}
                for k, v in zip(
                    ["Rent", "Wages", "Employer costs"], ["1.2", "1.1", "1.1"], strict=True
                )
            },
        ),
    )
    assert (r.profit_cents, r.profit_delta_cents) == ("1097500", "-652500")
    assert project(b, full(b, {"Ingredients": {"multiplier": "1.15"}})).profit_cents == "1206250"


def test_mixed_credit_and_rounding():
    b = fixture(
        line("Sales", 1000000, "sales"), line("Bill", 100000), line("Credit", -500), line("Half", 1)
    )
    m = {
        "driver": "mixed_volume",
        "fixed_cents": "40000",
        "multiplier": "1.10",
        "change_cents": "5000",
    }
    a = full(
        b,
        {"Bill": m, "Credit": {"driver": "remove"}, "Half": {"multiplier": "1.5"}},
        volume="1.25",
        added_fixed_cents="100",
    )
    r = project(b, a)
    assert [e.projected_cents for e in r.effects] == ["131500", "0", "2"]
    assert int(r.sales_delta_cents) + sum(int(e.impact_cents) for e in r.effects) - 100 == int(
        r.profit_delta_cents
    )
    assert project(b, full(b, {"Credit": {"driver": "retain"}})).profit_delta_cents == "0"
    with pytest.raises(InvalidPlan):
        project(b, a.model_copy(update={"lines": [a.lines[0]] * 3}))


def test_targets():
    b = fixture(
        line("Sales", 10000000, "sales"), line("Rent", 6000000), line("Food", 4000000, "cogs")
    )
    r = project(
        b,
        full(
            b,
            desired_profit_cents="1000000",
            open_days=30,
            average_check_cents="3200",
            capacity=104,
        ),
    )
    assert (r.required.sales_cents, r.required.whole_checks, r.target.sales_cents) == (
        "10000000",
        "105",
        "11666667",
    )
    assert "capacity" in r.required.reasons[0]
    assert project(b, full(b, price="0")).required.sales_cents is None
    for s in [0, 4000000]:
        b = fixture(line("Sales", s, "sales"), line("Food", 4000000, "cogs"))
        assert project(b, full(b)).required.sales_cents is None


@pytest.mark.parametrize(
    "lost,delta,required", [("0", "-60000", "500000"), ("30000", "-90000", "550000")]
)
def test_shift(lost, delta, required):
    b = fixture()
    a = Incremental(
        mode="incremental",
        baseline_revision_id=b.revision,
        new_sales_cents="400000",
        fixed_change_cents="300000",
        contribution_rate="0.60",
        lost_contribution_cents=lost,
        average_check_cents="3200",
        open_days=25,
    )
    r = project(b, a)
    assert (r.profit_delta_cents, r.required.sales_cents, r.required.whole_checks) == (
        delta,
        required,
        "7",
    )
    if lost == "0":
        assert Decimal(r.required.checks_per_day) == Decimal("6.25")


def test_line_rounding_and_repeating_margin():
    b = fixture(line("Sales", 3, "sales"), line("A", 1), line("B", 1))
    assert project(b, full(b)).points == "0"
    r = project(b, full(b, {k: {"multiplier": "0.49"} for k in ("A", "B")}))
    assert (r.costs_cents, r.fixed_cents, r.variable_cents) == ("0", "0", "0")
    assert r.required.sales_cents == "1"


def test_signed_frozen_adjustment_and_mismatch():
    data = Inputs(
        basis="unknown",
        convention="signed",
        lines=[
            Line(label="Food", origin="csv", category="sales", source="10000"),
            Line(label="Returns", origin="csv", category="discounts", source="-1000"),
            Line(label="Rent", key="R", origin="csv", category="occupancy", source="-2500"),
            Line(
                label="Rent",
                key="R",
                origin="adjustment",
                category="occupancy",
                source="-500",
                reason="Reversal",
            ),
            line("Equipment", 100, "depreciation"),
            line("Interest", 550, "interest"),
            Line(label="Principal", included=False, source="5000", reason="Excluded"),
        ],
    )
    r = review(data, True)

    def adapt():
        return baseline(
            uuid4(), 2, "2026-01", uuid4(), "UTC", "1.0.0", True, data, r.normalized, r.totals, []
        )

    b = adapt()
    assert [x.cents for x in b.costs] == ["2500", "-500", "100"]
    assert b.costs[1].adjustment and not b.costs[0].matchable
    edits = [Allocation(ref=x.ref, driver="retain" if x.adjustment else "fixed") for x in b.costs]
    a = FullMonth(mode="full", confirmed=True, lines=edits, baseline_revision_id=b.revision)
    assert project(b, a).profit_cents == "6900"
    r.normalized[2] = "2501"
    with pytest.raises(InvalidPlan, match="reconcile"):
        adapt()


def test_exact_target_and_denominators():
    # One cent at one third contribution gives an exact three-cent target.
    b = fixture(line("Sales", 3, "sales"), line("Fixed", 1), line("Food", 2, "cogs"))
    r = project(b, full(b, average_check_cents="1", open_days=3))
    assert (r.required.sales_cents, r.required.whole_checks) == ("3", "1")
    a = Incremental(
        mode="incremental",
        baseline_revision_id=b.revision,
        new_sales_cents="1",
        fixed_change_cents="1",
        contribution_rate="0.5",
        open_days=0,
    )
    r = project(b, a)
    assert r.profit_delta_cents == "0" and r.required.daily_cents is None
    assert project(b, a.model_copy(update={"contribution_rate": "0"})).required.sales_cents is None
    with pytest.raises(InvalidPlan):
        project(b, full(b, {"Fixed": {"driver": "mixed_sales", "fixed_cents": "1"}}))


def test_offsetting_subtotals_and_category_mismatch():
    sales = line("Sales", 10000, "sales")
    bills = [line("Food", 1000, "cogs"), line("Credit", -1000, "other")]
    with pytest.raises(InvalidPlan, match="subtotal"):
        fixture(sales, *(x.model_copy(update={"subtotal": True}) for x in bills))
    data = Inputs(basis="cash", convention="magnitudes", lines=[sales, *bills])
    r = review(data, False)
    with pytest.raises(InvalidPlan, match="reconcile"):
        baseline(
            uuid4(),
            1,
            "2026-01",
            uuid4(),
            "UTC",
            "1.0.0",
            False,
            data,
            ["10000", "900", "-900"],
            r.totals,
            [],
        )


def test_capacity_and_order_independent_signed_bridge():
    rows = [line("Sales", 101, "sales"), line("Fee", 11), line("Credit", -3)]
    for order in [rows, rows[::-1]]:
        b = fixture(*order)
        edits = {"Fee": {"driver": "sales"}, "Credit": {"driver": "retain"}}
        a = full(
            b,
            edits,
            price="1.5",
            volume="0.5",
            added_fixed_cents="7",
            average_check_cents="25",
            open_days=1,
            staffing_threshold=3,
        )
        r = project(b, a)
        assert (r.sales_cents, r.costs_cents, r.profit_cents, r.profit_delta_cents) == (
            "76",
            "12",
            "64",
            "-29",
        )
        assert any("another staffing" in w for w in r.warnings)
        assert sum(int(e.impact_cents) for e in r.effects) == 3
        zero = project(
            b, full(b, edits, volume="0", capacity=1, open_days=1, average_check_cents="25")
        )
        assert not any("Provide open days" in w for w in zero.warnings)
