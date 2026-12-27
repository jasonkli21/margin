from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from margin.adapters.csv_import import parse, parse_amount
from margin.application.errors import Problem
from margin.domain.statements import Inputs, Line, aggregate, compare, review


def actuals(lines):
    return Inputs(basis="cash", convention="magnitudes", lines=lines)


def line(category, value):
    return Line(label=category, category=category, source=str(value))


def test_fixture_a():
    rows = parse(Path("tests/fixtures/fixture-a.csv").read_bytes(), {})
    totals = aggregate(actuals(rows))
    assert totals.margin == "14"
    assert {
        k: totals.amounts[k]
        for k in ("net_sales", "gross", "loaded", "prime", "costs", "profit", "net")
    } == {
        "net_sales": "12500000",
        "gross": "8875000",
        "loaded": "4125000",
        "prime": "7750000",
        "costs": "10750000",
        "profit": "1750000",
        "net": "1750000",
    }
    more = rows + [
        line("depreciation", 50000),
        line("interest", 70000),
        line("tax", 30000),
        Line(label="Principal", source="100000", included=False, reason="Loan"),
    ]
    result = aggregate(actuals(more))
    assert result.amounts["profit"] == "1700000" and result.amounts["net"] == "1600000"


def test_credits():
    rows = [line("sales", 10000), line("discounts", 1000), line("cogs", 2500), line("cogs", -500)]
    assert aggregate(actuals(rows)).amounts["profit"] == "7000"
    signed = Inputs(
        basis="cash",
        convention="signed",
        lines=parse(
            b"label,amount,category\nSales,100,sales\nRent,(25),occupancy\nCredit,5,occupancy", {}
        ),
    )
    assert aggregate(signed).amounts["profit"] == "8000"
    assert aggregate(actuals([])).unavailable
    assert parse_amount("(1,230.07)") == "-123007"


@given(
    st.lists(
        st.tuples(
            st.sampled_from(["sales", "discounts", "other", "employer", "income"]),
            st.integers(-(10**12), 10**12),
        ),
        max_size=100,
    )
)
def test_bridge(rows):
    new = [line(*x) for x in rows]
    prior = [line("occupancy", 1), line("sales", 5000)]
    a, b = aggregate(actuals(new)), aggregate(actuals(prior))
    assert aggregate(actuals(new[::-1])) == a
    bridge = compare(a, b, new, prior)
    assert sum(int(x.impact) for x in bridge.effects) == int(a.amounts["profit"]) - 4999


def test_duplicate_total():
    data = actuals(
        [line("sales", 1), Line(label="Total sales", category="sales", reviewed=True, source="1")]
    )
    assert any("components" in e for e in review(data, False).errors)


@pytest.mark.parametrize(
    "bad", [b"foo", b"1.003", b"1e5", b"NaN", b'1"2', b"1,000", b'"1,00"', b"\x00", b"\xff", b'"1']
)
def test_bad_csv(bad):
    with pytest.raises(Problem):
        parse(b"label,amount\nFood," + bad, {})


def test_quoted_csv_and_boundaries():
    sample = b'Ledger,Name,USD\r\n10,"Cold, ""fresh"" drinks","(12,345.67)"\r\n'
    rows = parse(sample, {"label": "Name", "amount": "USD", "account_key": "Ledger"})
    assert rows[0].label == 'Cold, "fresh" drinks' and rows[0].source == "-1234567"
    with pytest.raises(Problem):
        parse(b"label,amount,employee\nFood,100,private", {})
    with pytest.raises(Problem):
        parse(b"label,amount\n" + 2001 * b"Food,1\n", {})
    with pytest.raises(Problem):
        parse(b"label,amount," + b"key," * 12, {})
    assert len(parse(b"label,amount\n" + 2000 * b"Food,1\n", {})) == 2000


def test_coverage_duplicate_and_reclassification():
    rows = [
        line("sales", 1000),
        Line(label="Wages", source="200", category="labor", reclassified=True),
    ]
    result = aggregate(actuals(rows))
    assert result.amounts["labor_in_cogs"] == "200"
    assert result.amounts["profit"] == "800"
    repeated = review(actuals(rows + rows), False)
    assert all("Similar rows" in flags for flags in repeated.flags.values())
    assert any("Review flagged" in e for e in repeated.errors)


def test_production_rejects_emulator_and_unverified_connection(monkeypatch):
    from margin.adapters.auth import firebase
    from margin.adapters.config import database_url

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("FIREBASE_PROJECT_ID", "margin-example")
    monkeypatch.setenv("FIREBASE_WEB_API_KEY", "AIza" + "x" * 35)
    monkeypatch.setenv("FIREBASE_AUTH_EMULATOR_HOST", "127.0.0.1:9099")
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+psycopg://user:dummy@localhost/margin?sslmode=require"
    )
    with pytest.raises(ValueError):
        database_url()
    with pytest.raises(ValueError):
        firebase()


def test_split_keys_do_not_invent_reclassification():
    rows = [Line(label=c, key="shared", category=c, source="7") for c in ("labor", "employer")]
    omitted = Line(
        label="Ignored", category="labor", reclassified=True, included=False, reason="Duplicate"
    )
    totals = aggregate(actuals(rows))
    bridge = compare(totals, totals, [*rows, omitted], rows[::-1])
    assert not any(e.reclassified for e in bridge.effects)
    assert bridge.delta == "0"


def test_signed_reversals_and_below_operating():
    data = Inputs(
        basis="cash",
        convention="signed",
        lines=parse(
            b"label,amount,category\nFood,5,sales\nReturn,-1,discounts\nFee,-2,other\nRefund,0.01,other\nInterest,-0.25,interest\nGain,1,income",
            {},
        ),
    )
    totals = aggregate(data)
    assert totals.amounts["net_sales"] == "400"
    assert totals.amounts["profit"] == "201"
    assert totals.amounts["net"] == "276"
    assert totals.margin == "50.25"


@pytest.mark.parametrize(
    "raw", [b"label,amount,api_key\nFood,1,x", b"label,amount,category\nFood,1,slaes"]
)
def test_reject_sensitive_headers_and_unknown_mapping(raw):
    with pytest.raises(Problem):
        parse(raw, {})


def test_adjustment_to_source_total_is_not_a_component():
    data = Inputs(
        basis="cash",
        convention="magnitudes",
        attested=True,
        sales_control="500",
        net_control="500",
        coverage=dict.fromkeys(
            ["cogs", "labor", "employer", "occupancy", "utilities", "other"], "zero"
        ),
        lines=[
            Line(label="Net sales", source="500", category="sales", origin="csv", reviewed=True),
            Line(
                label="Credit",
                source="-1",
                category="sales",
                origin="adjustment",
                reason="Correction",
                reviewed=True,
            ),
        ],
    )
    result = review(data, True)
    assert not result.errors
    assert result.source.amounts["net"] == "500"
    assert result.adjustment_impacts == {1: "-1"}
    assert result.totals.amounts["net"] == "499"


def test_large_controls_and_close_percentage_changes():
    from decimal import Decimal

    rows = parse(b"label,amount,category\nA,9999999999999.99,sales\nB,0.01,sales", {})
    data = Inputs(
        basis="cash",
        convention="magnitudes",
        lines=rows,
        attested=True,
        coverage=dict.fromkeys(
            ["cogs", "labor", "employer", "occupancy", "utilities", "other"], "zero"
        ),
        net_control="1000000000000000",
        sales_control="1000000000000000",
    )
    assert review(data, True).errors == []
    prior = [line("sales", 999999999999998), line("labor", 1)]
    new = [line("sales", 999999999999999), line("labor", 1)]
    bridge = compare(aggregate(actuals(new)), aggregate(actuals(prior)), new, prior)
    assert Decimal(bridge.points) > 0
    assert Decimal(bridge.share_changes["labor"]) < 0
