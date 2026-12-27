import io
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID, uuid4
from zipfile import ZipFile

import pytest
from margin.adapters.store import Store
from margin.http.main import app
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_api import SETUP, client, create, headers, owner, publish  # noqa: F401
from test_outcomes import inputs

PLAN = {"kind": "forecast", "name": "=Synthetic", "as_of": "2026-03", "basis": "cash"}
CASH = {
    "kind": "cash",
    "name": "Base",
    "start": "2026-03-01",
    "opening": "500000",
    "reserve": "200000",
    "opening_status": "confirmed",
    "events": [],
}


def checked(response):
    assert response.status_code == 200, response.text[:350]
    return response.json()


def preview(c, h, b, data):
    return checked(c.post(b + "/workspace/previews", headers=h, json=data))


def confirm(c, h, b, v, key=None):
    return c.post(
        b + "/workspace",
        headers=key or headers(h, v["sequence"] - 1),
        json={k: v[k] for k in ("previous_id", "inputs", "preview_hash")},
    )


def save(c, h, b, p):
    return checked(confirm(c, h, b, preview(c, h, b, p)))


def test_history(client):  # noqa: F811
    c = client
    _, h, b = owner(c)

    def month(n, sales, cost, base=None):
        draft = create(c, h, b, f"2026-{n:02}", inputs=inputs(sales, cost), base=base)
        if base:
            checked(c.patch(draft, headers=headers(h), json=inputs(sales, cost)))
        return checked(publish(c, draft, headers(h, 2 if base else 1), base))["id"]

    for n in range(1, 4):
        month(n, 9000 + n * 1000, 8800)
    a = save(c, h, b, PLAN)
    annual = a["result"]["annual"]
    assert annual["lines"]["sales"] == "13200000" and annual["profit"] == "2640000"
    assert all(m["profit"] == "220000" and m["margin"] == "20" for m in a["result"]["months"])
    budget = save(c, h, b, PLAN | {"kind": "budget", "method": "copy", "source": a["id"]})
    april = month(4, 10600, 8900)
    data = {"kind": "tracking", "name": "Review", "plans": [a["id"], budget["id"]]}
    comparison = save(c, h, b, data)
    assert comparison["result"]["basis"] == "cash"
    first = comparison["result"]["monthly"]["Actual vs budget"][0]
    assert (
        first["gap"] == "-50000"
        and first["effects"]["sales"] == "-40000"
        and first["effects"]["cogs"] == "-10000"
    )
    assert len(comparison["result"]["missing"]) == 11
    stale = preview(c, h, b, PLAN | {"as_of": "2026-04"})
    key = next(iter(checked(c.get(b + "/insights", headers=h))["items"]))
    save(c, h, b, {"kind": "dismiss", "evidence": key})
    assert key not in checked(c.get(b + "/insights", headers=h))["items"]
    month(4, 10600, 9000, april)
    assert confirm(c, h, b, stale).status_code == 409
    assert checked(c.get(b + "/insights", headers=h))["items"]
    assert preview(c, h, b, data | {"pins": [april]})["result"] == comparison["result"]
    assert preview(c, h, b, data)["result"]["monthly"]["Actual vs budget"][0]["gap"] == "-60000"
    updated = save(c, h, b, PLAN | {"as_of": "2026-04"})
    assert updated["previous_id"] == a["id"] and updated["result"]["retrospective"]
    assert checked(c.get(b + "/workspace/" + a["id"], headers=h)) == a
    csv = c.get(b + "/export?scope=workspace&versions=" + a["id"], headers=h)
    assert "'=Synthetic" in csv.text
    archive = ZipFile(io.BytesIO(c.get(b + "/export?scope=account", headers=h).content))
    rows = json.loads(archive.read("workspace_versions.json"))
    assert [row["id"] for row in rows[:3]] == [a["id"], budget["id"], comparison["id"]]
    assert len(rows) == 5 and all("author" not in row for row in rows)


def test_invoice_recipe_cash(client):  # noqa: F811
    c = client
    _, h, b = owner(c)
    p = {
        "kind": "ingredient",
        "supplier": "Grove",
        "product": "Plum",
        "ingredient": "Tomatoes",
        "unit": "kg",
        "packs": "1",
        "size": "5",
        "usable_percent": "80",
        "cost": "4000",
        "effective": "2026-01-01",
        "portions": "100",
    }
    save(c, h, b, p)
    save(
        c,
        h,
        b,
        p
        | {
            "ingredient": "Bread",
            "size": "1",
            "unit": "each",
            "usable_percent": "100",
            "cost": "180",
        },
    )
    recipe = {
        "kind": "recipe",
        "name": "Toast",
        "price": "1200",
        "portions": "1",
        "effective": "2026-02-01",
        "ingredients": [
            {"ingredient": "Tomatoes", "amount": "150", "unit": "g"},
            {"ingredient": "Bread", "amount": "1", "unit": "each"},
        ],
    }
    dish = save(c, h, b, recipe)
    assert dish["result"]["food"] == "330" and dish["result"]["contribution"] == "870"
    assert dish["result"]["food_percent"] == "27.5"
    for n in [1, 2]:
        raw = Path(f"tests/fixtures/invoice-{n}.pdf").read_bytes()
        doc = checked(
            c.post(
                b + "/intake/extract",
                headers=h,
                data={"kind": "invoice"},
                files={"file": ("a.pdf", raw)},
            )
        )
        assert doc["invoice"]["total"] == ("5200" if n == 1 else "4600")
    raw = Path("apps/web/public/invoice.csv").read_bytes()
    invoice = checked(
        c.post(
            b + "/intake/extract",
            headers=h,
            data={"kind": "invoice"},
            files={"file": ("a.csv", raw)},
        )
    )["invoice"]
    invoice.update(obligation=True, portions="100")
    invoice["items"][0].update(ingredient="Tomatoes", usable_percent="80", approved=True)
    assert (
        c.post(b + "/workspace/previews", headers=h, json=invoice | {"total": "5201"}).status_code
        == 422
    )
    bill = save(c, h, b, invoice)
    delta = bill["result"]["impacts"][0]
    assert delta["change"] == "-30" and delta["period_change"] == "-3000"
    assert save(c, h, b, invoice)["duplicate"]
    menu = checked(c.get(b + "/menu?as_of=2026-03-01", headers=h))
    assert menu["dishes"][dish["id"]]["food"] == "360"
    current = checked(c.get(b + "/insights", headers=h))
    assert next(iter(current["items"].values()))["section"] == "invoice"
    event = {
        "day": "2026-03-15",
        "amount": "5200",
        "flow": "payment",
        "label": "Grove",
        "invoice": bill["id"],
    }
    assert save(c, h, b, CASH | {"events": [event]})["result"]["days"][14]["closing"] == "494800"
    assert (
        c.post(
            b + "/workspace/previews", headers=h, json=CASH | {"events": [event, event]}
        ).status_code
        == 422
    )
    sale = {
        "kind": "mix",
        "name": "March",
        "month": "2026-03",
        "sales": [
            {
                "item": "A",
                "day": "2026-03-02",
                "recipe": "Toast",
                "quantity": "100",
                "returned": "1",
                "discounts": "100",
                "refunds": "1200",
            }
        ],
    }
    report = save(c, h, b, sale)
    assert report["result"]["food"] == "35640" and report["result"]["contribution"] == "83060"
    assert checked(c.get(b + "/workspace/" + dish["id"], headers=h)) == dish
    assert not checked(c.get(b + "/periods", headers=h))
    assert checked(c.get(b + "/workspace", headers=h))["mappings"] == {"A": "Toast"}
    changed = invoice | {"total": "5400", "items": [invoice["items"][0] | {"unit_price": "5000"}]}
    replacement = save(c, h, b, changed)
    assert replacement["previous_id"] == bill["id"]
    assert replacement["result"]["impacts"][0]["before"]["food"] == "360"
    assert (
        c.post(b + "/workspace/previews", headers=h, json=CASH | {"events": [event]}).status_code
        == 409
    )
    assert checked(c.get(b + "/workspace/" + report["id"], headers=h)) == report


def test_scope_and_replay(client, monkeypatch):  # noqa: F811
    c = client
    uid, h, b = owner(c)
    _, other, foreign = owner(c)
    v = preview(c, h, b, CASH)
    key = headers(h, 0)
    with monkeypatch.context() as patch:

        def fail(*args):
            raise RuntimeError()

        patch.setattr(Store, "audit", fail)
        assert confirm(c, h, b, v, key).status_code == 500
    assert not checked(c.get(b + "/workspace", headers=h))["versions"]
    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(lambda _: checked(confirm(c, h, b, v, key)), range(2))) == [v, v]
    w = preview(c, h, b, CASH | {"reserve": "0"})
    assert confirm(c, h, b, w, key).status_code == 409
    assert confirm(c, h, b, w, headers(h, 0)).status_code == 412
    assert c.get(b + "/workspace", headers=other).status_code == 404
    assert c.get(foreign + "/workspace/" + v["id"], headers=other).status_code == 404
    assert (
        c.post(
            foreign + "/workspace/previews", headers=other, json=CASH | {"alternative_to": v["id"]}
        ).status_code
        == 404
    )
    with app.state.engine.connect() as conn:
        for rollback in (False, True):
            tx = conn.begin()
            db = Store(conn, uid, uuid4())
            assert not db.rows("SELECT id FROM workspace_versions")
            db.authorize(UUID(b.split("/")[-1]))
            assert len(db.rows("SELECT id FROM workspace_versions WHERE business_id=:b")) == 1
            tx.rollback() if rollback else tx.commit()
            assert not conn.scalar(text("SELECT count(*) FROM workspace_versions"))
            conn.rollback()
        for sql in [
            "DELETE FROM workspace_versions",
            "UPDATE workspace_versions SET title='X'",
            "INSERT INTO workspace_versions(business_id) VALUES(:foreign)",
        ]:
            with pytest.raises(DBAPIError), conn.begin():
                db = Store(conn, uid, uuid4())
                db.authorize(UUID(b.split("/")[-1]))
                db.run(sql, foreign=foreign.split("/")[-1])


def test_closure_race(client):  # noqa: F811
    c = client
    _, h, b = owner(c)
    raw = Path("apps/web/public/mix.csv").read_bytes()
    batch = checked(
        c.post(
            b + "/intake/extract",
            headers=h,
            data={"kind": "mix"},
            files={"file": ("example.csv", raw)},
        )
    )
    v = preview(c, h, b, batch["mix"])
    with ThreadPoolExecutor(2) as pool:
        written = pool.submit(confirm, c, h, b, v)
        closed = pool.submit(
            c.request, "DELETE", b, headers=headers(h), json={"name": SETUP["name"]}
        )
        assert closed.result().status_code == 202
        assert written.result().status_code in (200, 401, 404)
    assert confirm(c, h, b, v).status_code == 401


def test_reserve_priority_and_racing_saves(client):  # noqa: F811
    c = client
    _, h, b = owner(c)
    today = checked(c.get(b + "/workspace", headers=h))["today"]
    a = preview(c, h, b, CASH | {"start": today, "opening": "-1"})
    d = preview(c, h, b, CASH | {"start": today, "opening": "-2"})
    with ThreadPoolExecutor(2) as pool:
        replies = list(pool.map(lambda v: confirm(c, h, b, v), [a, d]))
    assert sorted(x.status_code for x in replies) == [200, 412]
    alerts = checked(c.get(b + "/insights", headers=h))["items"]
    assert next(iter(alerts.values()))["code"] == "reserve"
    assert len(checked(c.get(b + "/workspace", headers=h))["versions"]) == 1


def test_largest_gap_date_and_corrected_bill(client):  # noqa: F811
    from datetime import date, timedelta

    c = client
    _, h, b = owner(c)
    start = checked(c.get(b + "/workspace", headers=h))["today"]
    due = (date.fromisoformat(start) + timedelta(days=3)).isoformat()
    invoice = {
        "kind": "invoice",
        "supplier": "A",
        "number": "1",
        "issued": start,
        "due": due,
        "status": "unpaid",
        "obligation": True,
        "tax": "0",
        "freight": "0",
        "fees": "0",
        "credits": "0",
        "total": "501",
        "portions": "1",
        "items": [
            {
                "description": "Goods",
                "quantity": "1",
                "unit": "each",
                "size": "1",
                "unit_price": "501",
            }
        ],
    }
    bill = save(c, h, b, invoice)
    event = {"label": "A", "day": due, "flow": "payment", "amount": "501", "invoice": bill["id"]}
    plan = save(c, h, b, CASH | {"start": start, "opening": "199999", "events": [event]})

    def alerts():
        return list(checked(c.get(b + "/insights", headers=h))["items"].values())

    assert alerts()[0]["period"] == due and alerts()[0]["impact"] == "502"
    save(c, h, b, invoice | {"status": "paid", "obligation": False})
    assert checked(c.get(b + "/insights", headers=h))["stale_cash"] == plan["id"]
    assert not any(item["code"] == "reserve" for item in alerts())
    assert checked(c.get(b + "/workspace/" + plan["id"], headers=h)) == plan


def test_future_statement_excluded_from_planning(client):  # noqa: F811
    c = client
    _, h, b = owner(c)
    checked(publish(c, create(c, h, b, "9998-01"), headers(h)))
    assert not checked(c.get(b + "/workspace", headers=h))["published"]
    assert (
        c.post(
            b + "/workspace/previews",
            headers=h,
            json=PLAN | {"as_of": "9998-01", "provisional": True},
        ).status_code
        == 422
    )


def test_workspace_rejects_complete_foreign_writes_and_parent(client):  # noqa: F811
    uid, _h, url = owner(client)
    foreign_uid, other, foreign = owner(client)
    own_id = UUID(url.split("/")[-1])
    foreign_id = UUID(foreign.split("/")[-1])
    predecessor = save(client, other, foreign, CASH)
    # Both businesses and authors exist. Check the precise denial, since an
    # incomplete insert could fail solely on a required column.
    sql = """INSERT INTO workspace_versions
        (business_id,author,id,title,source_key,kind,sequence,previous_id,
         zone,preview_hash,fingerprint,inputs,result)
        VALUES (:tenant,:author,:id,'Base',:source,'cash',:seq,:parent,
        :zone,:hash,:fingerprint,cast(:inputs as jsonb),cast(:result as jsonb))"""
    with app.state.engine.connect() as conn:
        with conn.begin():
            db = Store(conn, foreign_uid, uuid4())
            db.authorize(foreign_id)
            source = db.one("SELECT source_key FROM workspace_versions WHERE business_id=:b")[
                "source_key"
            ]
        for tenant, author, parent, code in [
            (foreign_id, foreign_uid, None, "42501"),
            (own_id, foreign_uid, None, "42501"),
            (own_id, uid, predecessor["id"], "23503"),
        ]:
            with pytest.raises(DBAPIError) as failure, conn.begin():
                db = Store(conn, uid, uuid4())
                db.authorize(own_id)
                assert not db.rows(
                    "SELECT id FROM workspace_versions WHERE business_id=:target", target=foreign_id
                )
                db.run(
                    sql,
                    tenant=tenant,
                    author=author,
                    id=uuid4(),
                    source=source,
                    seq=2 if parent else 1,
                    parent=parent,
                    zone=predecessor["zone"],
                    hash=predecessor["preview_hash"],
                    fingerprint=predecessor["fingerprint"],
                    inputs=json.dumps(predecessor["inputs"]),
                    result=json.dumps(predecessor["result"]),
                )
            assert failure.value.orig.sqlstate == code
