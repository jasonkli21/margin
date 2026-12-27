from datetime import UTC, datetime, timedelta
from uuid import uuid4

from margin.domain.outcomes import Actual, Expectation, compare
from margin.domain.planning import project
from margin.domain.statements import Inputs, Line, review
from test_planning import fixture, full, line


def test_signed_effects_new_cost_rounding_and_identity():
    rule = Line(
        key="R",
        label="Rent",
        category="occupancy",
        origin="rule",
        rule_id=uuid4(),
        rule_version=1,
        source="500",
    )
    food = Line(key="F", label="Food", category="cogs", source="1")
    credit = Line(key="C", label="Credit", category="other", source="-50")
    base = fixture(line("Sales", 1000, "sales"), rule, food, credit)
    inputs = full(base, {"Credit": {"driver": "retain"}}, volume="1.5", added_fixed_cents="100")
    plan = Expectation(
        baseline=base, inputs=inputs, result=project(base, inputs), engine_version="planning-1.0.1"
    )
    now = datetime.now(UTC)

    def run(rent, ingredient, credit, plan=plan):
        statement = Inputs(
            basis="cash",
            convention="magnitudes",
            lines=[
                line("Sales", 1600, "sales"),
                rent,
                ingredient,
                credit,
                Line(
                    label="Review adjustment", category="other", origin="adjustment", source="-25"
                ),
                line("New bill", 120, "utilities"),
                line("Tax", 500, "tax"),
            ],
        )
        saved = review(statement, False)
        actual = Actual(
            revision=uuid4(),
            sequence=2,
            month="2026-02",
            published_at=now,
            first_published_at=now - timedelta(days=2),
            location=base.location,
            zone="UTC",
            basis="cash",
            engine=base.engine,
            imported=False,
            totals=saved.totals,
            warnings=[],
        )
        return compare(
            plan, "2026-02", now - timedelta(days=1), actual, statement, saved.normalized
        )

    result = run(rule, food, credit)
    # 1500 - (500 + 2 - 50 + 100) = 948. Actual 1600 - (500 + 1 - 50 - 25 + 120) = 1054.
    assert (
        result.summary[0].planned,
        result.summary[0].reported,
        result.summary[0].difference,
    ) == ("948", "1054", "106")
    assert sorted(int(x.impact) for x in result.effects) == [-120, 0, 1, 25, 100, 100]
    assert len(result.matched_costs) == 3
    assert any("Retrospective" in w for w in result.warnings)
    changed = run(
        rule.model_copy(update={"rule_id": uuid4()}),
        food.model_copy(update={"key": "F2"}),
        credit.model_copy(update={"source": "50"}),
    )
    assert not changed.matched_costs
    legacy = plan.model_copy(
        update={
            "engine_version": "planning-1.0.0",
            "baseline": base.model_copy(
                update={"costs": [c.model_copy(update={"origin": None}) for c in base.costs]}
            ),
        }
    )
    old = run(rule, food, credit, legacy)
    assert old.effects == result.effects and not old.matched_costs

    assert next(x for x in result.effects if x.allowance).impact == "100"
    # Equal and opposite category errors must not become a plausible bridge.
    amounts = base.totals.amounts | {"cogs": "2", "occupancy": "499"}
    corrupt = base.model_copy(
        update={"totals": base.totals.model_copy(update={"amounts": amounts})}
    )
    fallback = run(rule, food, credit, plan.model_copy(update={"baseline": corrupt}))
    assert fallback.summary == result.summary
    assert not fallback.effects and not fallback.matched_costs
    assert any("Investigate" in w for w in fallback.warnings)
    inconsistent = plan.result.model_copy(update={"costs_delta_cents": "0"})
    blocked = run(rule, food, credit, plan.model_copy(update={"result": inconsistent}))
    assert blocked.blocked and not blocked.summary
