from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
from uuid import UUID, uuid4

import pytest
from margin.adapters.store import Store
from margin.http.main import app
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_api import DATA, client, create, headers, owner, publish  # noqa: F401


def setup(c):
    uid, h, url = owner(c)
    inputs = {
        **DATA,
        "lines": [
            {"label": "Sales", "category": "sales", "source": "1000000"},
            {"label": "Rent", "category": "occupancy", "source": "800000", "key": "A"},
        ],
        "coverage": {k: v for k, v in DATA["coverage"].items() if k != "occupancy"},
    }
    rid = publish(c, create(c, h, url, inputs=inputs), headers(h)).json()["id"]
    a = {
        "baseline_revision_id": rid,
        "mode": "incremental",
        "fixed_change_cents": "300000",
        "new_sales_cents": "400000",
        "contribution_rate": "0.60",
    }
    return uid, h, url, a, inputs


def preview(c, h, url, a):
    p = c.post(url + "/previews", headers=h, json=a)
    assert p.status_code == 200, p.text
    return {
        "inputs": a,
        "name": "Shift",
        "target_month": "2026-03",
        "preview_hash": p.json()["preview_hash"],
    }


def test_decisions(client, monkeypatch):  # noqa: F811
    c = client
    _, h, url, a, inputs = setup(c)
    plans = url + "/plans"
    body = preview(c, h, url, a)
    assert c.get(plans, headers=h).json() == []
    for bad in [
        {"volume": "1"},
        {"contribution_rate": "1.1"},
        {"contribution_rate": "NaN"},
        {"open_days": 1.2},
    ]:
        assert c.post(url + "/previews", headers=h, json=a | bad).status_code == 422
    assert (
        c.post(plans, headers=headers(h), json=body | {"preview_hash": "0" * 64}).status_code == 409
    )
    key = headers(h)
    with monkeypatch.context() as patch:

        def fail(*args):
            raise RuntimeError()

        patch.setattr(Store, "audit", fail)
        assert c.post(plans, headers=key, json=body).status_code == 500
    assert c.get(plans, headers=h).json() == []

    def save(k):
        return c.post(plans, headers=k, json=body)

    with ThreadPoolExecutor(2) as pool:
        one, two = pool.map(save, [key, key])
    assert one.status_code == 200 and one.json() == two.json(), one.text
    v = one.json()
    assert v["preview"]["result"]["profit_cents"] == "140000"
    path = plans + "/" + v["plan_id"]
    assert c.post(plans, headers=key, json=body | {"name": "Changed"}).status_code == 409
    other = c.post(plans, headers=headers(h), json=body | {"target_month": "2026-04"}).json()
    for x in [v, other]:
        assert (
            c.post(
                url + "/comparisons", headers=h, json={"versions": [v["id"], x["id"]]}
            ).status_code
            == 422
        )
    rid = a["baseline_revision_id"]
    edit = create(c, h, url, base=rid)
    inputs["lines"][1]["source"] = "810000"
    assert c.patch(edit, headers=headers(h), json=inputs).status_code == 200
    new = publish(c, edit, headers(h, 2), rid).json()["id"]
    assert save(headers(h)).status_code == 409
    assert save(key).json() == v
    a["baseline_revision_id"] = new
    body = preview(c, h, url, a)
    assert c.post(path + "/versions", headers=headers(h), json=body).status_code == 409
    body["rebase_from"] = v["id"]
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(lambda _: c.post(path + "/versions", headers=headers(h), json=body), range(2))
        )
    assert sorted(x.status_code for x in results) == [200, 412]
    latest = c.get(path, headers=h).json()
    assert latest["preview"]["result"]["profit_cents"] == "130000"
    assert latest["previous_id"] == v["id"]
    old = c.get(path + "?version=" + v["id"], headers=h).json()
    assert old["current_revision"] == new and old["preview"]["result"] == v["preview"]["result"]
    assert c.get(path + "?version=" + other["id"], headers=h).status_code == 404


def test_plan_isolation(client):  # noqa: F811
    c = client
    uid, h, url, a, _ = setup(c)
    uid2, h2, url2, a2, _ = setup(c)
    body = preview(c, h, url, a)
    v = c.post(url + "/plans", headers=headers(h), json=body).json()
    assert c.post(url2 + "/previews", headers=h2, json=a).status_code == 404
    assert (
        c.post(url2 + "/comparisons", headers=h2, json={"versions": [v["id"]]}).status_code == 404
    )
    assert c.get(url2 + "/plans/" + v["plan_id"], headers=h2).status_code == 404
    with app.state.engine.connect() as conn:
        for rollback in (True, False):
            with conn.begin():
                store = Store(conn, uid, uuid4())
                store.authorize(UUID(url.split("/")[-1]))
                for table in ("plans", "plan_versions"):
                    assert store.one(f"SELECT count(*) n FROM {table}")["n"] == 1
                if rollback:
                    conn.rollback()
            with conn.begin():
                for table in ("plans", "plan_versions"):
                    assert conn.scalar(text(f"SELECT count(*) FROM {table}")) == 0
                second = Store(conn, uid2, uuid4())
                second.authorize(UUID(url2.split("/")[-1]))
                for table in ("plans", "plan_versions"):
                    assert second.one(f"SELECT count(*) n FROM {table}")["n"] == 0
        for code, query in zip(
            ["23514", "42501", "42501", "42501", "42501", "42501", "23503"],
            [
                "UPDATE plans SET version=version+1",
                "UPDATE plans SET business_id=business_id",
                "UPDATE plan_versions SET name='rewrite'",
                "DELETE FROM plan_versions",
                "DELETE FROM plans",
                "INSERT INTO plans(business_id,id) VALUES(:foreign,gen_random_uuid())",
                """INSERT INTO plan_versions(business_id,id,plan_id,sequence,previous_id,baseline_id,author,name,target,mode,engine,preview_hash,snapshot)
            SELECT business_id,gen_random_uuid(),plan_id,2,id,:rid,author,name,target,mode,engine,preview_hash,snapshot FROM plan_versions""",
            ],
            strict=True,
        ):
            with pytest.raises(DBAPIError) as denied, conn.begin():
                db = Store(conn, uid, uuid4())
                db.authorize(UUID(url.split("/")[-1]))
                db.run(
                    query, foreign=UUID(url2.split("/")[-1]), rid=UUID(a2["baseline_revision_id"])
                )
            assert denied.value.orig.sqlstate == code


def test_large_preview(client):  # noqa: F811
    c = client
    _, h, url = owner(c)
    data = {
        **DATA,
        "lines": [
            *DATA["lines"],
            *[{"label": f"Cost {i}", "category": "other", "source": "1"} for i in range(200)],
        ],
        "coverage": {k: v for k, v in DATA["coverage"].items() if k != "other"},
    }
    rid = publish(c, create(c, h, url, inputs=data), headers(h)).json()["id"]
    src = c.get(url + "/baselines/" + rid, headers=h).json()["baseline"]
    lines = [{"ref": x["ref"], "driver": "fixed"} for x in src["costs"]]
    a = {"mode": "full", "baseline_revision_id": rid, "lines": lines, "confirmed": True}
    assert c.post(url + "/previews", headers=h, json=a | {"confirmed": 1}).status_code == 422
    key = preview(c, h, url, a)["preview_hash"]
    times = []
    for _ in range(10):
        start = perf_counter()
        assert (
            preview(c, h, url, a | {"lines": lines[::-1], "volume": "1.00"})["preview_hash"] == key
        )
        times.append(perf_counter() - start)
    print("Local 200 costs median ms", round(sorted(times)[5] * 1000))
    for invalid in [
        lines[:-1],
        lines[:-1] + [lines[0]],
        lines[:-1] + [lines[0] | {"ref": "unknown"}],
    ]:
        assert c.post(url + "/previews", headers=h, json=a | {"lines": invalid}).status_code == 422


def test_correction_race(client):  # noqa: F811
    c = client
    _, h, url, a, data = setup(c)
    body = preview(c, h, url, a)
    assert (
        body["preview_hash"]
        != preview(c, h, url, a | {"lost_contribution_cents": "0"})["preview_hash"]
    )
    rid = a["baseline_revision_id"]
    edit = create(c, h, url, base=rid)
    data["lines"][1]["source"] = "810000"
    assert c.patch(edit, headers=headers(h), json=data).status_code == 200
    with ThreadPoolExecutor(2) as pool:
        save = pool.submit(c.post, url + "/plans", headers=headers(h), json=body)
        correction = pool.submit(publish, c, edit, headers(h, 2), rid)
    new = correction.result().json()["id"]
    result = save.result()
    saved = c.get(url + "/plans", headers=h).json()
    if result.status_code == 409:
        assert saved == []
    else:
        assert result.status_code == 200 and len(saved) == 1
        assert saved[0]["baseline_id"] == rid and saved[0]["current_revision"] == new
        assert result.json()["preview"]["result"]["profit_cents"] == "140000"


def test_retired_read_requires_deliberate_upgrade(client, monkeypatch):  # noqa: F811
    c = client
    _, h, url, a, _ = setup(c)
    body = preview(c, h, url, a)
    old = c.post(url + "/plans", headers=headers(h), json=body).json()
    path = url + "/plans/" + old["plan_id"]
    monkeypatch.setattr("margin.application.decisions.ENGINE", "test-successor")
    history = c.get(path, headers=h).json()
    assert history["retired"] and history["preview"] == old["preview"]
    fresh = preview(c, h, url, a)
    assert fresh["preview_hash"] != body["preview_hash"]
    assert c.post(path + "/versions", headers=headers(h), json=fresh).status_code == 409
    upgraded = c.post(
        path + "/versions", headers=headers(h), json=fresh | {"upgrade_from": old["engine"]}
    )
    assert upgraded.status_code == 200 and upgraded.json()["previous_id"] == old["id"]


def test_target_calendar_history_and_receipts(client):  # noqa: F811
    c = client
    uid, h, url, a, _ = setup(c)
    plans = url + "/plans"
    body = preview(c, h, url, a | {"open_days": 29})
    key = headers(h)
    assert c.post(plans, headers=key, json=body | {"target_month": "2026-02"}).status_code == 422
    body["target_month"] = "2028-02"
    old = c.post(plans, headers=key, json=body).json()
    history = plans + "/" + old["plan_id"] + "/versions"
    update = headers(h)
    fresh = c.post(history, headers=update, json=body)
    assert fresh.status_code == 200 and fresh.headers["etag"] == '"2"'
    assert c.post(history, headers=update, json=body).json() == fresh.json()
    assert c.post(history, headers=headers(h), json=body).status_code == 412
    assert [x["sequence"] for x in c.get(history, headers=h).json()] == [2, 1]
    assert c.get(history + "?offset=2", headers=h).json() == []
    assert c.get(plans + "/" + str(uuid4()) + "/versions?offset=1", headers=h).status_code == 404
    with app.state.engine.begin() as conn:
        store = Store(conn, uid, uuid4())
        store.authorize(UUID(url.split("/")[-1]))
        for table in ("plan_versions", "audit_events", "write_receipts"):
            field = "action" if table == "audit_events" else "operation"
            where = "" if table == "plan_versions" else f" AND {field}='decision'"
            assert (
                store.one(f"SELECT count(*) n FROM {table} WHERE business_id=:b" + where)["n"] == 2
            )


def test_unlinked_version_rejected(client):  # noqa: F811
    uid, h, url, a, _ = setup(client)
    body = preview(client, h, url, a)
    assert client.post(url + "/plans", headers=headers(h), json=body).status_code == 200
    with pytest.raises(DBAPIError) as denied, app.state.engine.begin() as conn:
        db = Store(conn, uid, uuid4())
        db.authorize(UUID(url.split("/")[-1]))
        db.run("""INSERT INTO plan_versions(business_id,id,plan_id,sequence,previous_id,baseline_id,author,name,target,mode,engine,preview_hash,snapshot)
        SELECT business_id,gen_random_uuid(),plan_id,2,id,baseline_id,author,name,target,mode,engine,preview_hash,snapshot FROM plan_versions WHERE business_id=:b""")
    assert denied.value.orig.sqlstate == "23514"
