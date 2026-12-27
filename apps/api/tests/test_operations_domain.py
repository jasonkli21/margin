from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from hypothesis import given
from hypothesis import strategies as st
from margin.adapters.intake import extract
from margin.application.errors import Problem
from margin.domain.cash import Cash, allocate, schedule
from margin.domain.forecast import Closed, MonthlyPlan, forecast, period, shift, variance
from margin.domain.insights import expense, signals
from margin.domain.menu import Mix, Pack, Recipe, applicable, cost, pack_rate, sales_mix


def closed(month, sales="100000", labor="20000"):
    row = period(
        month,
        {
            "sales": sales,
            "labor": labor,
            "cogs": "30000",
            "occupancy": "10000",
            "other": "0",
            "depreciation": "0",
        },
    )
    return Closed(
        **row.model_dump(), revision=uuid4(), sequence=1, basis="cash", zone="UTC", engine="1.0.0"
    )


def test_contiguous_and_cutoff():
    p = MonthlyPlan(kind="forecast", name="Next", as_of="2026-12", basis="cash")
    history = {m: closed(m, "0") for m in ["2027-01", "2026-10"]}
    with pytest.raises(ValueError):
        forecast(p, history)
    history["2026-12"] = closed("2026-12")
    with pytest.raises(ValueError, match="provisional"):
        forecast(p, history)
    plan = forecast(p.model_copy(update={"provisional": True}), history)
    assert plan.months[0].month == "2027-01" and plan.months[-1].month == "2027-12"
    assert plan.annual.lines["sales"] == "1200000" and len(plan.baseline) == 1
    assert plan.retrospective
    prior = p.model_copy(update={"method": "prior"})
    with pytest.raises(ValueError):
        forecast(prior, history)
    year = {shift("2026-01", i): closed(shift("2026-01", i), str(i * 100)) for i in range(12)}
    assert forecast(prior, year).months[-1].lines["sales"] == "1100"


def test_compounding_precedence_and_reversal():
    p = MonthlyPlan.model_validate(
        {
            "kind": "budget",
            "name": "Next",
            "as_of": "2026-12",
            "basis": "cash",
            "method": "manual",
            "monthly_growth": "10",
            "fixed": {
                "sales": "10000",
                "other": "-100",
                "occupancy": "1500",
                "depreciation": "0",
                "labor": "0",
            },
            "ratios": {"cogs": "25"},
            "edits": [
                {"mode": "override", "month": "2027-01", "amount": "0", "group": "sales"},
                {"mode": "once", "month": "2027-01", "amount": "-100", "group": "occupancy"},
                {
                    "mode": "recurring",
                    "month": "2027-02",
                    "amount": "100",
                    "group": "labor",
                    "additional": True,
                },
            ],
        }
    )
    a, b, c = forecast(p, {}).months[:3]
    assert a.margin is None and a.profit == "-1300"
    assert b.profit == "7575" and b.lines["cogs"] == "3025"
    assert c.lines["cogs"] == "3328" and c.lines["labor"] == "100"
    assert variance(a, b).points is None
    with pytest.raises(ValueError):
        forecast(p.model_copy(update={"edits": p.edits * 2}), {})


@given(st.integers(0, 10**15), st.integers(1, 31))
def test_allocation(amount, n):
    parts = allocate(amount, n)
    assert len(parts) == n and sum(parts) == amount and max(parts) - min(parts) <= 1
    assert parts == sorted(parts, reverse=True)


def cash(**data):
    return Cash.model_validate(
        {
            "kind": "cash",
            "name": "Week",
            "start": "2024-01-01",
            "opening": "500000",
            "reserve": "200000",
            "opening_status": "confirmed",
            "events": [],
            **data,
        }
    )


def test_daily_low_and_opening_risk():
    payroll = {"label": "Payroll", "flow": "payment", "amount": "420000", "day": "2024-01-02"}
    receipt = {"label": "Settlement", "flow": "receipt", "amount": "350000", "day": "2024-01-05"}
    result = schedule(cash(events=[payroll, receipt]), {})
    assert len(result.days) == 91 and len(result.weeks) == 13
    assert result.low == "80000" and result.gap == "120000" and result.below == date(2024, 1, 2)
    assert result.weeks[0].closing == result.weeks[1].opening == "430000"
    for first, second in zip(result.days[:-1], result.days[1:], strict=True):
        assert first.closing == second.opening
        assert int(first.closing) == int(first.opening) + int(first.receipts) - int(first.payments)
    early = receipt | {"day": "2024-01-01"}
    alt = schedule(cash(events=[early, payroll]), {})
    assert alt.low == "430000" and not alt.below and alt.weeks[0].closing == "430000"
    risk = schedule(cash(opening="-1", events=[early, payroll | {"status": "paid"}]), {})
    assert risk.negative == date(2024, 1, 1) and risk.low == "349999" and risk.gap == "200001"


def test_month_end_and_exception():
    rent = {
        "label": "Rent",
        "flow": "payment",
        "amount": "100",
        "day": "2024-01-31",
        "frequency": "monthly",
    }
    result = schedule(cash(events=[rent]), {})
    assert [f.day for f in result.flows] == [
        date(2024, 1, 31),
        date(2024, 2, 29),
        date(2024, 3, 31),
    ]
    result = schedule(
        cash(
            events=[
                rent
                | {
                    "exceptions": [
                        {"scheduled": "2024-02-29"},
                        {"scheduled": "2024-03-31", "move_to": "2024-03-28"},
                    ]
                }
            ]
        ),
        {},
    )
    assert [f.day.day for f in result.flows] == [31, 28]


def test_deposit_replacement():
    assert allocate(1000, 3) == [334, 333, 333]
    ref = uuid4()
    p = MonthlyPlan(kind="forecast", name="Next", as_of="2023-12", basis="cash", provisional=True)
    sources = {ref: forecast(p, {"2023-12": closed("2023-12", "1000")})}
    dep = {"month": "2024-01", "forecast": ref, "fee_percent": "1", "delay": 1, "splits": 3}
    paid = {
        "day": "2024-01-14",
        "label": "Settlement",
        "amount": "340",
        "flow": "receipt",
        "replaces": "2024-01-12",
    }
    result = schedule(cash(events=[paid], deposits=[dep]), sources)
    assert result.processing_fees == "10" and result.days[-1].closing == "501000"
    assert len(result.flows) == 3
    with pytest.raises(ValueError):
        schedule(cash(events=[paid, paid], deposits=[dep]), sources)


def test_thresholds_and_sparse_share():
    prior = [90000, 95000, 100000, 100000, 105000, 400000]
    assert expense(130000, prior) == ("30000", "30.0% above median")
    assert not expense(130000, prior[:3])
    assert not expense(124999, prior)
    assert not expense(179999, [150000] * 4)
    assert expense(180000, [150000] * 4)
    assert expense(25000, [0] * 4) and not expense(25000, [-10] * 4)
    old = closed("2026-01")
    assert not signals(closed("2026-02", "-50"), {old.month: old}, None)
    assert not signals(closed("2026-02", labor="21999"), {old.month: old}, None)
    assert (
        signals(closed("2026-02", labor="22000"), {old.month: old}, None)[0].code == "share.labor"
    )


def test_units_missing_yield_ties_and_fractional_mix():
    p = Pack(
        ingredient="Milk",
        product="Bottle",
        supplier="Farm",
        unit="l",
        effective=date(2026, 1, 1),
        size="1",
        packs="1",
        cost="100",
        usable_percent="100",
    )
    assert pack_rate(p) == Decimal("0.1")
    for invalid in ({"size": "0"}, {"usable_percent": "101"}, {"usable_percent": "0"}):
        with pytest.raises(ValueError):
            pack_rate(p.model_copy(update=invalid))
    dish = Recipe.model_validate(
        {
            "kind": "recipe",
            "name": "Drink",
            "price": "150",
            "portions": "3",
            "effective": "2026-01-01",
            "ingredients": [{"ingredient": "Milk", "unit": "each", "amount": "1"}],
        }
    )
    assert cost(dish, {})[0].contribution is None
    book = [(uuid4(), p.model_copy(update={"cost": "120"})), (uuid4(), p)]
    with pytest.raises(ValueError):
        cost(dish, applicable(book, p.effective))
    dish = dish.model_copy(
        update={"ingredients": [dish.ingredients[0].model_copy(update={"conversion": "1000"})]}
    )
    row = {"day": "2026-01-01", "item": "A", "recipe": "Drink", "quantity": "1"}
    batch = Mix.model_validate(
        {"kind": "mix", "month": "2026-01", "name": "Orders", "sales": [row] * 3}
    )
    result = sales_mix(batch, book, [(uuid4(), dish)], None)
    assert [x.food for x in result.rows] == ["33", "34", "33"]
    assert result.food == "100" and result.contribution == "350"


@pytest.mark.parametrize(
    "raw,name",
    [
        (b"%PDF-1.7", "a.csv"),
        (b"bad", "a.pdf"),
        (b"%PDF-1.7", "a.pdf"),
        (b"x" * 2097153, "a.csv"),
        (b"customer,email\na,b", "a.csv"),
    ],
)
def test_bounded_intake(raw, name):
    with pytest.raises(Problem):
        extract(raw, "invoice", name)


def test_half_cent_survives_repeating_rates():
    from decimal import localcontext

    from margin.domain.menu import reprice

    with localcontext() as ctx:
        ctx.prec = 80
        price = Pack(
            ingredient="A",
            product="A",
            supplier="S",
            effective=date(2026, 1, 1),
            packs="1",
            size="26",
            unit="each",
            cost="1",
            usable_percent="100",
        )
        recipe = Recipe.model_validate(
            {
                "kind": "recipe",
                "name": "Dish",
                "effective": price.effective,
                "price": "500",
                "portions": "1",
                "ingredients": [{"ingredient": "A", "amount": "13", "unit": "each"}],
            }
        )
        book = [(uuid4(), price)]
        recipes = [(uuid4(), recipe)]
        assert cost(recipe, applicable(book, price.effective))[0].food == "1"
        sale = {"day": price.effective, "item": "A", "recipe": "Dish", "quantity": "1"}
        batch = Mix.model_validate(
            {"kind": "mix", "month": "2026-01", "name": "Sales", "sales": [sale] * 3}
        )
        report = sales_mix(batch, book, recipes, None)
        assert [r.food for r in report.rows] == ["1", "0", "1"]
        assert report.food == "2" and report.contribution == "1498"
        impact = reprice(
            [price.model_copy(update={"cost": "2"})], book, recipes, price.effective, "3", uuid4()
        ).impacts[0]
        assert impact.change == "0" and impact.period_change == "-2"


def test_earliest_calendar_month_has_no_prior_share():
    assert signals(closed("1000-01"), {}, None) == []


def test_reject_malformed_pos_quoting_and_numeric_dates():
    from margin.adapters.intake import POS

    for row in ['A"X,2026-01-01,1,0,0,0,10', "A,2026-01-01,1,0,0,0,10\nB,0,1,0,0,0,10"]:
        with pytest.raises(Problem):
            extract((POS + "\n" + row).encode(), "mix", "items.csv")


def test_compound_before_dividing_mean_at_half_cent():
    plan = MonthlyPlan(
        kind="forecast", name="Growth", as_of="2026-03", basis="cash", monthly_growth="65"
    )
    history = {m: closed(m, s) for m, s in [("2026-01", "3"), ("2026-02", "3"), ("2026-03", "4")]}
    assert forecast(plan, history).months[0].lines["sales"] == "6"


def test_paid_occurrence_cannot_hide_unpaid_repeats():
    e = {
        "label": "Rent",
        "amount": "100",
        "day": "2024-01-01",
        "flow": "payment",
        "frequency": "monthly",
    }
    with pytest.raises(ValueError, match="one-time"):
        schedule(cash(events=[e | {"status": "paid"}]), {})
    remaining = schedule(cash(events=[e | {"exceptions": [{"scheduled": "2024-01-01"}]}]), {})
    assert remaining.days[-1].closing == "499800"


def test_pdf_concurrency_is_bounded():
    from margin.adapters.intake import PDF_SLOT

    with PDF_SLOT, pytest.raises(Problem) as error:
        extract(b"%PDF-1.7", "invoice", "a.pdf")
    assert error.value.status == 429


def test_settlements_and_bills_cannot_be_skipped_while_linked():
    ref = uuid4()
    p = MonthlyPlan(kind="forecast", name="Next", as_of="2023-12", basis="cash", provisional=True)
    sources = {ref: forecast(p, {"2023-12": closed("2023-12", "1000")})}
    dep = {"month": "2024-01", "forecast": ref, "fee_percent": "0", "delay": 0, "splits": 1}
    event = {
        "day": "2024-01-31",
        "label": "Linked",
        "amount": "1000",
        "exceptions": [{"scheduled": "2024-01-31"}],
    }
    for link in [
        {"flow": "payment", "invoice": uuid4()},
        {"flow": "receipt", "replaces": "2024-01-31"},
    ]:
        with pytest.raises(ValueError, match="linked"):
            schedule(cash(events=[event | link], deposits=[dep]), sources)
    with pytest.raises(ValueError, match="calendar date"):
        cash(start="0")


def test_opening_tie_and_later_deeper_breach():
    receipt = {"label": "Settlement", "flow": "receipt", "day": "2024-01-01", "amount": "400000"}
    payroll = {"label": "Payroll", "flow": "payment", "day": "2024-01-02", "amount": "500000"}
    tie = schedule(cash(opening="100000", events=[receipt, payroll | {"amount": "400000"}]), {})
    assert tie.gap_day == date(2024, 1, 1) and tie.low_day == date(2024, 1, 2)
    late = receipt | {"day": "2024-01-06"}
    base = cash(opening="600000", reserve="250000", events=[payroll, late])
    result = schedule(base, {})
    assert (result.low, result.gap, result.weeks[0].closing) == ("100000", "150000", "500000")
    moved = schedule(cash(opening="600000", reserve="250000", events=[payroll, receipt]), {})
    assert moved.weeks[0].closing == "500000" and moved.below is None
    deeper = schedule(
        cash(
            opening="600000",
            reserve="250000",
            events=[payroll, late, payroll | {"day": "2024-01-08"}],
        ),
        {},
    )
    assert (
        deeper.gap == "250000"
        and deeper.below == date(2024, 1, 2)
        and deeper.gap_day == date(2024, 1, 8)
    )


def test_parser_timeout_releases_slot(monkeypatch):
    import subprocess
    from pathlib import Path

    from margin.adapters.intake import pdf

    def timed_out(*args, **kwargs):
        assert kwargs["timeout"] == 5 and kwargs["env"] == {}
        raise subprocess.TimeoutExpired("parser", 5)

    raw = Path("tests/fixtures/invoice-1.pdf").read_bytes()
    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "run", timed_out)
        with pytest.raises(Problem) as error:
            pdf(raw)
        assert error.value.status == 422
    assert pdf(raw)[0]["total"] == "52.00"


def test_forecast_checks_components_even_when_profit_still_matches():
    from margin.domain.forecast import actual

    amounts = {
        "sales": "101000",
        "discounts": "1000",
        "net_sales": "100000",
        "cogs": "30000",
        "gross": "70000",
        "labor": "18000",
        "employer": "1500",
        "owner": "500",
        "loaded": "20000",
        "occupancy": "10000",
        "other": "4000",
        "utilities": "1000",
        "depreciation": "500",
        "costs": "65500",
        "profit": "34500",
    }
    result = actual(amounts, "2026-01")
    assert result.profit == "34500" and result.lines["other"] == "5000"
    for field in ("gross", "discounts", "employer", "costs"):
        contradictory = amounts | {field: str(int(amounts[field]) + 1)}
        with pytest.raises(ValueError, match="reconcile"):
            actual(contradictory, "2026-01")
