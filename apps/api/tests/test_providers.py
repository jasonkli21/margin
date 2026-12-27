from copy import deepcopy

import pytest
from margin.adapters.providers import pages, quickbooks, square
from margin.application.errors import Problem


def test_quickbooks_statement_and_correction():
    def accounts(cursor, timeout):
        assert timeout == 5
        return 200, {
            "QueryResponse": {
                "startPosition": int(cursor or 1),
                "Account": [{"Id": str(i)} for i in range(100)] if not cursor else [{"Id": "100"}],
            }
        }

    row = {"type": "Data", "ColData": [{"value": "Rent", "id": "100"}, {"value": "800.00"}]}
    report = {
        "Header": {
            "StartPeriod": "2024-02-01",
            "EndPeriod": "2024-02-29",
            "Currency": "USD",
            "ReportName": "ProfitAndLoss",
            "ReportBasis": "Cash",
        },
        "Rows": {"Row": [{"type": "Section", "Rows": {"Row": [row]}, "Summary": {"ColData": []}}]},
    }
    a = quickbooks(report, accounts)
    assert a == quickbooks(report, accounts)
    assert a.record.inputs.lines[0].source == "80000" and not a.record.inputs.attested
    row["ColData"][1]["value"] = "799.99"
    b = quickbooks(report, accounts)
    assert b.source == a.source and b.fingerprint != a.fingerprint
    with pytest.raises(Problem):
        quickbooks(report, lambda *_: (200, {"Fault": {"Error": []}}))


def test_square_returns_and_changed_order():
    def usd(n):
        return {"currency": "USD", "amount": n}

    item = {
        "catalog_object_id": "toast",
        "quantity": "2",
        "uid": "line",
        "gross_sales_money": usd(2000),
        "total_discount_money": usd(100),
    }
    order = {
        "location_id": "demo",
        "id": "A",
        "closed_at": "2026-04-01T01:00:00Z",
        "state": "COMPLETED",
        "line_items": [item],
    }
    refund = {
        **order,
        "id": "B",
        "line_items": [],
        "returns": [
            {
                "return_line_items": [
                    {
                        "catalog_object_id": "toast",
                        "quantity": "1",
                        "uid": "R",
                        "gross_return_money": usd(1000),
                        "total_discount_money": usd(50),
                    }
                ]
            }
        ],
    }

    def run(second):
        return square(
            lambda cursor, _: (
                200,
                {"orders": [second, refund]} if cursor else {"orders": [order], "cursor": "next"},
            ),
            "demo",
            "2026-03",
            "America/Chicago",
        )

    a = run(order)
    assert [r.net for r in a.record.sales] == ["1900", "-950"]
    assert a.record.sales[1].returned == "1"
    duplicate = {**order, "id": "C", "line_items": [item, item]}
    with pytest.raises(Problem, match="duplicate"):
        run(duplicate)
    changed = deepcopy(order)
    changed["line_items"][0]["gross_sales_money"] = usd(2500)
    with pytest.raises(Problem):
        run(changed)
    order.update(changed)
    assert run(changed).fingerprint != a.fingerprint


def test_incomplete_pages_fail_closed():
    calls = []

    def failure(*_):
        calls.append(1)
        raise TimeoutError

    for fetch in [failure, lambda *_: (429, {}), lambda *_: (200, {"cursor": "same"})]:
        with pytest.raises(Problem):
            list(pages(fetch, "square"))
    assert len(calls) == 3


def test_invalid_payloads_have_safe_failures():
    with pytest.raises(Problem, match="Incomplete provider data"):
        quickbooks({}, lambda *_: (200, {}))
    with pytest.raises(Problem, match="Incomplete provider data"):
        square(lambda *_: (200, {"orders": [{}]}), "demo", "2026-03", "UTC")
