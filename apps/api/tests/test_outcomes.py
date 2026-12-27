import csv
import io
import json
import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from uuid import UUID, uuid4
from zipfile import ZipFile

import pytest
from margin.adapters.auth import recent
from margin.adapters.store import Store
from margin.application import exports
from margin.application.decisions import Preview
from margin.application.errors import Problem
from margin.domain.outcomes import Actual, compare
from margin.http.main import app
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from test_api import DATA, SETUP, client, create, headers, owner, publish  # noqa: F401
from test_decisions import preview, setup


def inputs(*values):
    cats = ["sales", "cogs", "labor", "occupancy", "other"]
    return {
        **DATA,
        "lines": [
            {
                "category": cat,
                "source": str(n * 100),
                "label": cat,
                "key": "same" if i in (1, 2) else cat,
                "reviewed": True,
            }
            for i, (cat, n) in enumerate(zip(cats, values, strict=False))
        ],
        "coverage": {k: "zero" for k in DATA["coverage"] if k not in cats[: len(values)]},
    }


def fixture(c):
    uid, h, url = owner(c)
    rid = publish(c, create(c, h, url, inputs=inputs(10000, 3000, 3500, 1500)), headers(h)).json()[
        "id"
    ]
    costs = c.get(url + "/baselines/" + rid, headers=h).json()["baseline"]["costs"]
    a = {
        "mode": "full",
        "baseline_revision_id": rid,
        "confirmed": True,
        "volume": "1.1",
        "lines": [
            {"ref": x["ref"], "driver": "volume" if x["category"] == "cogs" else "fixed"}
            for x in costs
        ],
    }
    body = preview(c, h, url, a) | {"name": '=SUM(1,2) "店"', "target_month": "2026-02"}
    v = c.post(url + "/plans", headers=headers(h), json=body).json()
    return uid, h, url, v


def target(c, h, url):
    path = create(c, h, url, "2026-02", inputs=inputs(10800, 3180, 3700, 1560, 100))
    return publish(c, path, headers(h)).json()["id"]


def test_fixture_history_exports(client, monkeypatch):  # noqa: F811
    c = client
    uid, h, url, v = fixture(c)
    outcome = url + "/outcomes/" + v["id"]
    file = url + "/export?scope=comparison&versions=" + v["id"]
    assert c.get(outcome, headers=h).json()["outcome"] is None
    assert "Awaiting statement" in c.get(file, headers=h).text
    rid = target(c, h, url)
    o = c.get(outcome, headers=h).json()["outcome"]
    assert [x["difference"] for x in o["summary"]] == ["-44000", "-20000", "24000"]
    assert o["baseline_change"] == "26000"
    assert [x["impact"] for x in o["matched_costs"]] == [
        "-6000"
    ]  # duplicate ingredient and labor keys
    assert (
        c.post(
            url + "/comparisons", headers=h, json={"versions": [v["id"]], "revision": rid}
        ).json()[0]["outcome"]
        == o
    )
    assert [x["impact"] for x in o["effects"]] == ["-20000", "-20000", "12000", "-10000", "-6000"]
    assert [round(Decimal(o[k]), 2) for k in ("planned_margin", "reported_margin", "points")] == [
        Decimal("24.55"),
        Decimal("20.93"),
        Decimal("-3.62"),
    ]
    plan = Preview.model_validate(v["preview"])
    actual = Actual.model_validate(o["actual"])
    for basis in ("unknown", "accrual"):
        assert compare(
            plan, actual.month, actual.published_at, actual.model_copy(update={"basis": basis})
        ).blocked
    legacy = plan.model_copy(
        update={
            "engine_version": "planning-1.0.0",
            "result": plan.result.model_copy(update={"effects": []}),
        }
    )
    partial = compare(legacy, actual.month, actual.published_at, actual)
    assert not partial.effects and partial.summary[0].difference == "-44000"
    assert "Retrospective" in " ".join(partial.warnings)
    for sales in [0, -100]:
        totals = actual.totals.model_copy(
            update={
                "amounts": actual.totals.amounts
                | {"net_sales": str(sales), "profit": str(sales - 854000)}
            }
        )
        result = compare(
            plan, actual.month, actual.published_at, actual.model_copy(update={"totals": totals})
        )
        assert result.points is None and result.reported_margin is None
    answer = {"version_id": v["id"], "revision_id": rid, "status": "Partly implemented"}
    key = headers(h)

    def save(k):
        return c.post(url + "/reviews", headers=k, json=answer)

    with ThreadPoolExecutor(2) as pool:
        one, two = pool.map(save, [key, key])
    assert one.status_code == 200 and one.json() == two.json()
    assert (
        c.post(url + "/reviews", headers=key, json=answer | {"status": "Unsure"}).status_code == 409
    )
    old = "?review=" + one.json()["id"]
    pinned = file + "&revision=" + rid
    download = c.get(pinned, headers=h)
    assert download.headers["cache-control"] == "no-store"
    rows = list(csv.reader(io.StringIO(download.text)))
    assert ["Baseline operating profit cents", "200000"] in rows
    assert ["Reported profit change from baseline cents", "26000"] in rows
    assert rows[1][0] == "'" + v["name"]
    assert ["Operating profit", "270000", "226000", "-44000", "-44000"] in rows
    draft = create(c, h, url, "2026-02", base=rid)
    assert (
        c.patch(draft, headers=headers(h), json=inputs(10800, 3180, 3700, 1660, 100)).status_code
        == 200
    )
    assert publish(c, draft, headers(h, 2), rid).status_code == 200
    assert save(headers(h)).status_code == 409 and save(key).json() == one.json()
    assert c.get(url + "/plans", headers=h).json()[0]["outcome_status"] == "Updated actuals"
    assert c.get(outcome, headers=h).json()["outcome"]["summary"][0]["difference"] == "-54000"
    assert c.get(outcome + old, headers=h).json()["outcome"] == o
    assert c.get(pinned, headers=h).content == download.content
    assert c.get(file + "&review=" + one.json()["id"], headers=h).content == download.content
    assert c.get(outcome + "?revision=" + v["baseline_id"], headers=h).status_code == 404
    data = c.get(url + "/export?scope=account", headers=h)
    assert data.status_code == 200
    with ZipFile(io.BytesIO(data.content)) as z:
        manifest = json.loads(z.read("manifest.json"))
        assert set(manifest["files"]) == {k + ".json" for k in exports.FILES}
        for name, meta in manifest["files"].items():
            raw = z.read(name)
            assert uid.encode() not in raw and len(json.loads(raw)) == meta["count"]
        assert json.loads(z.read("plan_versions.json"))[0]["name"] == v["name"]
        assert json.loads(z.read("outcome_reviews.json"))[0]["snapshot"] == o
        assert len(json.loads(z.read("revisions.json"))) == 3
    ack = "/exports/" + data.headers["x-export-id"] + "/completed"
    assert c.post(url + ack, headers=h).status_code == 204
    assert c.post(url + ack, headers=h).status_code == 204
    other, h2, url2 = owner(c)
    assert c.post(url2 + ack, headers=h2).status_code == 404
    for path in [
        outcome,
        pinned,
        url + "/export?scope=account",
        outcome.replace(url, url2),
        pinned.replace(url, url2),
    ]:
        assert c.get(path, headers=h2).status_code == 404
    with app.state.engine.connect() as conn:
        for rollback in [False, True]:
            with conn.begin():
                db = Store(conn, uid, uuid4())
                db.authorize(UUID(url.split("/")[-1]))
                assert db.one("SELECT count(*) n FROM outcome_reviews")["n"] == 1
                events = db.rows(
                    "SELECT event,count(*) n FROM pilot_events WHERE business_id=:b GROUP BY event"
                )
                assert {e["event"]: e["n"] for e in events} == {
                    "setup_started": 1,
                    "preview_ready": 3,
                    "published": 3,
                    "scenario_saved": 1,
                    "outcome_reviewed": 1,
                    "export_completed": 1,
                }
                if rollback:
                    conn.rollback()
            with conn.begin():
                for table in ("outcome_reviews", "pilot_events"):
                    assert not conn.scalar(text(f"SELECT count(*) FROM {table}"))
                db = Store(conn, other, uuid4())
                db.authorize(UUID(url2.split("/")[-1]))
                assert not db.rows("SELECT * FROM outcome_reviews")
                assert not db.rows("SELECT * FROM pilot_events WHERE business_id<>:b")
        for sql in (
            "SELECT * FROM deletion_jobs",
            "DELETE FROM outcome_reviews",
            "UPDATE pilot_events SET ref=gen_random_uuid()",
            "SELECT * FROM claim_deletion()",
        ):
            with pytest.raises(DBAPIError), conn.begin():
                conn.execute(text(sql))
    monkeypatch.setattr(exports, "LIMIT", 100)
    assert c.get(url + "/export?scope=account", headers=h).status_code == 413


def test_incremental_and_signed_statement(client):  # noqa: F811
    c = client
    _, h, url, a, _ = setup(c)
    body = preview(c, h, url, a) | {"target_month": "2026-02"}
    v = c.post(url + "/plans", headers=headers(h), json=body).json()
    draft = c.post(
        url + "/drafts",
        headers=headers(h),
        files={
            "file": (
                "target.csv",
                b"label,amount,category\nSales,10800,sales\nIngredients,3180,cogs\nWages,3700,labor\nRent,1560,occupancy\nMarketing,101,other",
            )
        },
        data={"month": "2026-02", "basis": "cash", "convention": "magnitudes"},
    ).json()["draft"]
    path = url + "/drafts/" + draft["id"]
    data = draft["inputs"] | {
        "coverage": {"employer": "elsewhere", "utilities": "zero"},
        "attested": True,
        "sales_control": "1080000",
        "net_control": "225900",
    }
    data["lines"].append(
        {
            "category": "other",
            "source": "-100",
            "origin": "adjustment",
            "label": "@credit",
            "reason": "Correction",
            "reviewed": True,
        }
    )
    assert c.patch(path, headers=headers(h), json=data).status_code == 200
    rid = publish(c, path, headers(h, 2)).json()["id"]
    result = c.get(url + "/outcomes/" + v["id"], headers=h).json()["outcome"]
    assert not result["effects"] and len(result["summary"]) == 1
    assert result["summary"][0]["difference"] == "86000"
    raw = c.get(url + "/export?scope=statement&revision=" + rid, headers=h)
    rows = list(csv.reader(io.StringIO(raw.text)))
    assert ["Total", "profit", "225900", "226000"] in rows
    assert any(row[3:7] == ["'@credit", "other", "-100", "-100"] for row in rows)
    assert exports.safe(" \t\n\ufeff-123").startswith("'")


def test_recent(monkeypatch):
    monkeypatch.setattr("margin.adapters.auth.time.time", lambda: 1000)
    monkeypatch.setenv("RECENT_AUTH_SECONDS", "300")
    recent(700)
    for value in (699, None, True, "1000", 1001):
        with pytest.raises(Problem):
            recent(value)


def test_closure(client, monkeypatch):  # noqa: F811
    c = client
    _, h, url, _, _ = setup(c)
    _, h2, url2 = owner(c)
    key = headers(h)

    def close(k):
        return c.request("DELETE", url, headers=k, json={"name": SETUP["name"]})

    with monkeypatch.context() as m:
        m.setattr(
            "margin.adapters.auth.auth.verify_id_token",
            lambda *args, **kwargs: {"uid": "synthetic"},
        )
        assert c.get(url + "/export?scope=account", headers=h).status_code == 403
        assert close(key).status_code == 403
    assert close(h | headers(h2)).status_code == 404
    assert c.request("DELETE", url, headers=key, json={"name": "Wrong"}).status_code == 404
    with ThreadPoolExecutor(2) as pool:
        pending = pool.submit(close, key)
        write = c.post(
            url + "/drafts", headers=headers(h), json={"month": "2026-05", "inputs": DATA}
        )
        receipt = pending.result()
    assert write.status_code in (200, 401, 404)
    assert receipt.status_code == 202 and close(key).json() == receipt.json()
    assert close(headers(h)).status_code == 404
    assert c.get(url + "/export?scope=account", headers=h).status_code == 401
    assert c.post("/api/v1/businesses", headers=headers(h), json=SETUP).status_code == 401
    assert c.get(url2 + "/settings", headers=h2).status_code == 200


def test_retention(client):  # noqa: F811
    c = client
    _, h, url = owner(c)
    draft = create(c, h, url)
    bid = UUID(url.split("/")[-1])
    engine = create_engine(os.environ["MIGRATION_URL"], hide_parameters=True)
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE drafts SET updated_at=now()-interval '24 days' WHERE business_id=:b"),
            {"b": bid},
        )
    assert c.get(url + "/periods", headers=h).json()[0]["draft_expiry"]
    assert c.patch(draft, headers=headers(h), json=DATA).status_code == 200
    assert not c.get(url + "/periods", headers=h).json()[0]["draft_expiry"]
    with engine.begin() as conn:

        def run(sql):
            return conn.execute(text(sql), {"b": bid})

        run(
            "UPDATE drafts SET updated_at=now()-interval '30 days'+interval '1 second' WHERE business_id=:b"
        )
        run("SELECT * FROM retention(true)")
        assert run("SELECT count(*) FROM drafts WHERE business_id=:b").scalar() == 1
        run("UPDATE drafts SET updated_at=now()-interval '30 days' WHERE business_id=:b")
        run("UPDATE write_receipts SET expires_at=now() WHERE business_id=:b")
        run("SELECT * FROM retention(true)")
        for table in ["drafts", "draft_lines", "write_receipts"]:
            assert not run(f"SELECT count(*) FROM {table} WHERE business_id=:b").scalar()
        conn.rollback()
    engine.dispose()


def test_review_correction_race(client):  # noqa: F811
    c = client
    _, h, url, v = fixture(c)
    rid = target(c, h, url)
    draft = create(c, h, url, "2026-02", base=rid)
    c.patch(draft, headers=headers(h), json=inputs(10800, 3180, 3700, 1660, 100)).raise_for_status()
    answer = {"version_id": v["id"], "revision_id": rid, "status": "Unsure"}
    with ThreadPoolExecutor(2) as pool:
        pending = pool.submit(c.post, url + "/reviews", headers=headers(h), json=answer)
        publish(c, draft, headers(h, 2), rid).raise_for_status()
        response = pending.result()
    assert response.status_code in (200, 409)
    page = c.get(url + "/outcomes/" + v["id"], headers=h).json()
    assert page["current"] != rid
    assert [x["revision_id"] for x in page["history"]] == ([rid] if response.is_success else [])


def test_large_history_and_export_lock(client, monkeypatch):  # noqa: F811
    from threading import Event

    c = client
    _, h, url, a, _ = setup(c)
    body = preview(c, h, url, a)
    for _ in range(51):
        c.post(url + "/plans", headers=headers(h), json=body).raise_for_status()
    start = Event()
    allow = Event()
    iterate = Store.iterate

    def pause(self, sql):
        if "FROM plans " in sql:
            start.set()
            assert allow.wait(5)
        yield from iterate(self, sql)

    monkeypatch.setattr(Store, "iterate", pause)
    with ThreadPoolExecutor(2) as pool:
        pending = pool.submit(c.get, url + "/export?scope=account", headers=h)
        assert start.wait(5)
        write = pool.submit(c.post, url + "/plans", headers=headers(h), json=body)
        allow.set()
        archive = pending.result()
        write.result().raise_for_status()
    with ZipFile(io.BytesIO(archive.content)) as z:
        versions = json.loads(z.read("plan_versions.json"))
        assert len({x["id"] for x in versions}) == len(versions) == 51
        assert {x["current_id"] for x in json.loads(z.read("plans.json"))} == {
            x["id"] for x in versions
        }
    assert len(c.get(url + "/plans?offset=50", headers=h).json()) == 2


def test_csv_string_boundary():
    sheet = exports.Sheet()
    hostile = ["=1+2", "   -4", "\n\t@A1", "\ufeff+7", "\u200b＝cmd"]
    plain = ['quoted "comma, and\nnewline"', None, "漢" * 160]
    sheet.row(*hostile, *plain, -123)
    assert next(csv.reader(io.StringIO(sheet.content().decode()))) == ["'" + s for s in hostile] + [
        plain[0],
        "",
        plain[2],
        "-123",
    ]


def test_incompatible_target_and_waiting_export(client):  # noqa: F811
    _, h, url, v = fixture(client)
    download = url + "/export?scope=comparison&waiting=true&versions=" + v["id"]
    assert "Awaiting statement" in client.get(download, headers=h).text
    draft = create(client, h, url, "2026-02", inputs=DATA | {"basis": "accrual"})
    rid = publish(client, draft, headers(h)).json()["id"]
    assert client.get(download, headers=h).status_code == 409
    assert (
        client.get(url + "/plans", headers=h).json()[0]["outcome_status"]
        == "Comparison unavailable"
    )
    answer = {"version_id": v["id"], "revision_id": rid, "status": "Unsure"}
    assert client.post(url + "/reviews", json=answer, headers=headers(h)).status_code == 409
    page = client.get(url + "/outcomes/" + v["id"], headers=h).json()
    assert page["outcome"]["blocked"] and not page["history"]


def test_retention_skips_locked_renewal(client):  # noqa: F811
    _, h, url = owner(client)
    path = create(client, h, url)
    bid = UUID(url.split("/")[-1])
    admin = create_engine(os.environ["MIGRATION_URL"], hide_parameters=True)
    with admin.begin() as conn:
        conn.execute(
            text("UPDATE drafts SET updated_at=now()-interval '31 days' WHERE business_id=:b"),
            {"b": bid},
        )
    with admin.begin() as writer:
        writer.execute(text("SELECT FROM businesses WHERE business_id=:b FOR UPDATE"), {"b": bid})
        with admin.begin() as worker:
            worker.execute(text("SET LOCAL lock_timeout='2s'"))
            worker.execute(text("SELECT * FROM retention(true)"))
            assert (
                worker.scalar(text("SELECT count(*) FROM drafts WHERE business_id=:b"), {"b": bid})
                == 1
            )
            worker.rollback()
    assert client.patch(path, headers=headers(h), json=DATA).status_code == 200
    assert not client.get(url + "/periods", headers=h).json()[0]["draft_expiry"]
    admin.dispose()
