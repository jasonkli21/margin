import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from margin.adapters.store import Store
from margin.http.main import app
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

CSV = Path("apps/web/public/template.csv").read_bytes()
SETUP = {"name": "Test Cafe", "basis": "cash", "zone": "America/Chicago"}
DATA = {
    "basis": "cash",
    "convention": "magnitudes",
    "lines": [{"label": "Food", "source": "100", "category": "sales"}],
    "coverage": dict.fromkeys(
        ["cogs", "labor", "employer", "occupancy", "other", "utilities"], "zero"
    ),
    "attested": True,
}


@pytest.fixture(scope="module")
def client():
    assert (
        os.environ["APP_ENV"] in ("test", "local")
        and os.environ["FIREBASE_AUTH_EMULATOR_HOST"] == "127.0.0.1:9099"
    )
    with TestClient(app) as c:
        yield c


def identity():
    r = httpx.post(
        "http://127.0.0.1:9099/identitytoolkit.googleapis.com/v1/accounts:signUp?key=demo-key",
        json={"returnSecureToken": True},
    )
    return r.json()["localId"], {"Authorization": "Bearer " + r.json()["idToken"]}


def headers(h, v=1):
    return {**h, "If-Match": f'"{v}"', "Idempotency-Key": str(uuid4())}


def owner(c):
    uid, h = identity()
    result = c.post("/api/v1/businesses", json=SETUP, headers=headers(h))
    assert result.status_code == 200, result.text
    return uid, h, "/api/v1/businesses/" + result.json()["id"]


def create(c, h, url, month="2026-01", **extra):
    result = c.post(
        url + "/drafts", json={"month": month, "inputs": DATA, **extra}, headers=headers(h)
    )
    assert result.status_code == 200, result.text
    return url + "/drafts/" + result.json()["draft"]["id"]


def publish(c, path, h, base=None, save=False):
    return c.post(path + "/publish", json={"base": base, "save_mappings": save}, headers=h)


def test_identity(client):
    assert client.get("/api/v1/me").status_code == 401
    assert client.get("/api/v1/me", headers={"Authorization": "Bearer bad"}).status_code == 401
    _, h = identity()
    assert client.get("/api/v1/me", headers=h).json() is None
    key = headers(h)

    def setup(_):
        return client.post("/api/v1/businesses", json=SETUP, headers=key).json()

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(setup, range(2))
    assert a == b and a["id"]
    assert (
        client.post(
            "/api/v1/businesses", json={**SETUP, "name": "Different"}, headers=key
        ).status_code
        == 409
    )
    assert client.get("/api/v1/me", headers=h).json() == a
    assert client.get("/api/missing").status_code == 404


def test_publish_and_correction(client, monkeypatch):
    _, h, url = owner(client)
    _, other, _ = owner(client)
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda _: client.post(
                    url + "/drafts", headers=headers(h), json={"month": "2026-01", "inputs": DATA}
                ),
                range(2),
            )
        )
    assert sorted(r.status_code for r in results) == [200, 409]
    path = url + "/drafts/" + next(r.json()["draft"]["id"] for r in results if r.status_code == 200)
    assert client.get(path, headers=other).status_code == 404
    assert client.patch(path, json=DATA, headers=headers(other)).status_code == 404
    assert client.patch(path, json=DATA, headers=headers(h, 2)).status_code == 412
    key = headers(h)
    with monkeypatch.context() as patch:

        def fail(*args):
            raise RuntimeError("injected")

        patch.setattr(Store, "audit", fail)
        assert publish(client, path, key).status_code == 500
    assert client.get(url + "/periods", headers=h).json()[0]["history"] == []
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: publish(client, path, key), range(2)))
    assert results[0].json() == results[1].json() and results[0].status_code == 200, results[0].text
    assert publish(client, path, key, save=True).status_code == 409
    rid = results[0].json()["id"]
    original = client.get(url + "/revisions/" + rid, headers=h).json()
    edit = create(client, h, url, base=rid)
    assert (
        client.patch(
            edit,
            headers=headers(h),
            json={
                **DATA,
                "coverage": {k: v for k, v in DATA["coverage"].items() if k != "occupancy"},
                "lines": [
                    *DATA["lines"],
                    {"label": "Rent", "category": "occupancy", "source": "35"},
                ],
            },
        ).status_code
        == 200
    )
    assert publish(client, edit, headers(h, 2)).status_code == 409
    assert publish(client, edit, headers(h, 2), rid).json()["totals"]["amounts"]["profit"] == "65"
    assert client.get(url + "/revisions/" + rid, headers=h).json() == original
    assert len(client.get(url + "/periods", headers=h).json()[0]["history"]) == 2


def test_csv(client):
    _, h, url = owner(client)

    def upload(raw=CSV, month="2026-01"):
        return client.post(
            url + "/drafts",
            headers=headers(h),
            files={"file": ("test.csv", raw, "text/csv")},
            data={"month": month, "basis": "cash", "convention": "magnitudes"},
        )

    assert upload(b"label,label\n1,1").status_code == 422
    assert upload(b"a" * 2097153).status_code == 413
    first = upload()
    assert first.status_code == 200, first.text
    draft = first.json()["draft"]
    assert upload().json()["repeated"]
    path = url + "/drafts/" + draft["id"]
    data = {
        **draft["inputs"],
        "attested": True,
        "coverage": {"utilities": "zero", "other": "zero", "employer": "elsewhere"},
        "sales_control": "999999",
        "net_control": "200000",
    }
    r = client.patch(path, headers=headers(h), json=data)
    assert r.json()["review"]["gaps"] == {"net_sales": "1", "net": "0"}
    assert publish(client, path, headers(h, 2)).status_code == 422
    data["sales_control"] = "1000000"
    assert client.patch(path, headers=headers(h, 2), json=data).headers["etag"] == '"3"'
    result = publish(client, path, headers(h, 3), save=True).json()
    assert result["totals"]["amounts"]["profit"] == "200000"
    assert upload().json()["duplicate_revision"] == result["id"]
    second = upload(b"account_key,label,amount\n4000,Food sales,50", "2026-02").json()["draft"]
    assert second["inputs"]["lines"][0]["mapping_id"]
    path = url + "/drafts/" + second["id"]
    assert client.delete(path, headers=headers(h)).status_code == 204
    assert len(client.get(url + "/periods", headers=h).json()) == 1


def test_isolation(client):
    u, h, url = owner(client)
    v, _other, url2 = owner(client)
    a, b = url.split("/")[-1], url2.split("/")[-1]
    path = create(client, h, url)
    rid = publish(client, path, headers(h)).json()["id"]
    with app.state.engine.connect() as conn:
        for uid, bid in [(u, a), (v, b)]:
            with conn.begin():
                db = Store(conn, uid, uuid4())
                db.authorize(bid)
                assert str(db.one("SELECT business_id FROM businesses")["business_id"]) == bid
                assert len(db.rows("SELECT * FROM memberships")) == 1
            assert conn.scalar(text("SELECT count(*) FROM businesses")) == 0
            conn.rollback()
        for sql in [
            "UPDATE businesses SET business_id=:foreign",
            "UPDATE revisions SET sequence=20",
            "DELETE FROM statement_lines",
            "INSERT INTO accounts(business_id,account_key) VALUES(:foreign,'x')",
            "INSERT INTO memberships(business_id,subject) VALUES(:foreign,'x')",
            "INSERT INTO statement_lines(business_id,parent_id,position,details) VALUES(:b,:rid,5,'{}')",
        ]:
            with pytest.raises(DBAPIError), conn.begin():
                db = Store(conn, v, uuid4())
                db.authorize(b)
                db.run(sql, foreign=a, rid=rid)
            assert conn.scalar(text("SELECT count(*) FROM memberships")) == 0
            conn.rollback()
        with conn.begin():
            db = Store(conn, v, uuid4())
            db.run("SELECT set_config('margin.business',:target,true)", target=a)
            assert db.rows("SELECT * FROM businesses") == []


def test_recurring_review_effective_month_and_snapshot(client):
    _, h, url = owner(client)
    rules = {
        "version": 1,
        "items": [
            {
                "id": str(uuid4()),
                "key": "7000",
                "label": "Rent",
                "category": "occupancy",
                "cents": "45",
                "starts": "2026-02",
                "ends": "2026-02",
            }
        ],
    }
    endpoint = url + "/recurring-rules"
    assert client.put(endpoint, headers=headers(h), json=rules).status_code == 200
    assert client.put(endpoint, headers=headers(h), json=rules).status_code == 412
    january = create(client, h, url)
    assert len(client.get(january, headers=h).json()["inputs"]["lines"]) == 1
    path = create(client, h, url, "2026-02")
    data = client.get(path, headers=h).json()["inputs"]
    assert len(data["lines"]) == 2 and data["lines"][1]["origin"] == "rule"
    assert publish(client, path, headers(h)).status_code == 422
    data["lines"][1].update(reviewed=True, source="50")
    data["coverage"].pop("occupancy", None)
    assert client.patch(path, headers=headers(h), json=data).status_code == 200
    result = publish(client, path, headers(h, 2)).json()
    assert result["totals"]["amounts"]["profit"] == "50"
    rules["items"][0]["cents"] = "90"
    rules["version"] = 2
    assert client.put(endpoint, headers=headers(h, 2), json=rules).status_code == 200
    edit = create(client, h, url, "2026-02", base=result["id"])
    assert client.get(edit, headers=h).json()["inputs"]["lines"] == data["lines"]


def test_defaults_and_comparison(client):
    _, h, url = owner(client)
    first = publish(client, create(client, h, url), headers(h)).json()["id"]
    assert (
        client.patch(
            url + "/settings", json={**SETUP, "basis": "accrual"}, headers=headers(h)
        ).status_code
        == 200
    )
    assert client.patch(url + "/settings", json=SETUP, headers=headers(h)).status_code == 412
    for i, basis in enumerate(["unknown", "accrual", "cash"], 2):
        path = create(client, h, url, f"2026-0{i}", inputs={**DATA, "basis": basis})
        rid = publish(client, path, headers(h)).json()["id"]
        outcome = client.get(
            url + "/overview", params={"revision": rid, "compare": first}, headers=h
        )
        assert outcome.headers["cache-control"] == "no-store"
        report = outcome.json()
        assert report["prior"]["inputs"]["basis"] == "cash"
        if basis == "cash":
            assert report["bridge"]["delta"] == "0"
        else:
            assert report["reason"] and report["bridge"] is None


def test_immutable_and_foreign_keys(client):
    u, h, url = owner(client)
    _, other, foreign = owner(client)
    rid = publish(client, create(client, h, url), headers(h)).json()["id"]
    path = create(client, other, foreign)
    with app.state.engine.connect() as conn:
        for sql in [
            "INSERT INTO statement_lines(business_id,parent_id,position,details) VALUES(:b,:rid,100,'{}')",
            "INSERT INTO draft_lines(business_id,parent_id,position,details) VALUES(:b,:draft,100,'{}')",
            "UPDATE periods SET business_id=:target WHERE business_id=:b",
            "UPDATE statement_lines SET cents=200 WHERE business_id=:b",
        ]:
            with pytest.raises(DBAPIError) as exc, conn.begin():
                db = Store(conn, u, uuid4())
                db.authorize(url.split("/")[-1])
                db.run(sql, rid=rid, draft=path.split("/")[-1], target=foreign.split("/")[-1])
            assert exc.value.orig.sqlstate in ("23514", "23503", "42501")


def test_imported_correction_keeps_controls_and_source(client):
    _, h, url = owner(client)
    response = client.post(
        url + "/drafts",
        headers=headers(h),
        files={"file": ("test.csv", CSV)},
        data={"month": "2026-01", "basis": "cash", "convention": "magnitudes"},
    )
    draft = response.json()["draft"]
    path = url + "/drafts/" + draft["id"]
    data = {
        **draft["inputs"],
        "attested": True,
        "coverage": {"utilities": "zero", "other": "zero", "employer": "elsewhere"},
        "sales_control": "1000000",
        "net_control": "200000",
    }
    line = {
        "label": "Rent correction",
        "source": "100",
        "category": "occupancy",
        "origin": "adjustment",
        "reason": "Missing charge",
    }
    data["lines"].append(line)
    result = client.patch(path, headers=headers(h), json=data).json()
    assert result["review"]["totals"]["amounts"]["profit"] == "199900"
    assert result["review"]["adjustment_impacts"] == {"4": "-100"}
    rid = publish(client, path, headers(h, 2), save=True).json()["id"]
    edit = create(client, h, url, base=rid)
    inputs = client.get(edit, headers=h).json()["inputs"]
    assert inputs["sales_control"] == "1000000" and inputs["lines"][-1]["origin"] == "adjustment"
    inputs["lines"][0]["source"] = "5000"
    assert client.patch(edit, headers=headers(h), json=inputs).status_code == 422


def test_import_replacement_and_reuse(client):
    _, h, url = owner(client)
    path = create(client, h, url)
    files = {"file": ("source.csv", CSV)}
    values = {"month": "2026-01", "basis": "cash", "convention": "magnitudes"}
    assert (
        client.post(url + "/drafts", headers=headers(h), files=files, data=values).status_code
        == 409
    )
    values["replace"] = path.split("/")[-1]
    assert (
        client.post(url + "/drafts", headers=headers(h, 2), files=files, data=values).status_code
        == 412
    )
    assert client.get(path, headers=h).json()["inputs"]["lines"][0]["label"] == "Food"
    first = client.post(url + "/drafts", headers=headers(h), files=files, data=values).json()[
        "draft"
    ]

    def finish(draft):
        endpoint = url + "/drafts/" + draft["id"]
        inputs = {
            **draft["inputs"],
            "attested": True,
            "coverage": {"employer": "elsewhere", "utilities": "zero", "other": "zero"},
            "sales_control": "1000000",
            "net_control": "200000",
        }
        client.patch(endpoint, headers=headers(h), json=inputs).raise_for_status()
        return publish(client, endpoint, headers(h, 2), save=True).json()

    original = finish(first)
    before = client.get(url + "/revisions/" + original["id"], headers=h).json()
    raw = b"account_key,label,amount\n4000,Food sales,10000\n5000,Ingredients,3000\n6000,Loaded payroll,3500\n7000,Rent,1500"
    values.pop("replace")
    values["month"] = "2026-02"
    second = client.post(
        url + "/drafts", headers=headers(h), files={"file": ("data.csv", raw)}, data=values
    ).json()["draft"]
    assert all(x["mapping_id"] for x in second["inputs"]["lines"])
    assert finish(second)["totals"]["amounts"]["net"] == "200000"
    values["month"] = "2026-03"
    third = client.post(
        url + "/drafts",
        headers=headers(h),
        files={"file": ("data.csv", raw.replace(b"Rent", b"Lease"))},
        data=values,
    ).json()["draft"]
    assert "Label changed" in third["review"]["flags"]["3"]
    third["inputs"]["lines"][3].update(category="occupancy", reviewed=True)
    assert finish(third)["saved"][-1]["version"] == 2
    assert client.get(url + "/revisions/" + original["id"], headers=h).json() == before


def test_period_identity_and_forward_publication(client):
    uid, h, url = owner(client)
    first = publish(client, create(client, h, url), headers(h)).json()["id"]
    correction = create(client, h, url, base=first)
    client.patch(correction, headers=headers(h), json=DATA).raise_for_status()
    second = publish(client, correction, headers(h, 2), first).json()["id"]
    with app.state.engine.connect() as conn:
        for mutation, code in [
            ("month='2026-03-01'", "42501"),
            ("current_revision_id=NULL", "23514"),
            ("current_revision_id=:first, lock_version=lock_version+1", "23514"),
        ]:
            with pytest.raises(DBAPIError) as exc, conn.begin():
                db = Store(conn, uid, uuid4())
                db.authorize(url.split("/")[-1])
                db.run(f"UPDATE periods SET {mutation} WHERE business_id=:b", first=first)
            assert exc.value.orig.sqlstate == code
    period = client.get(url + "/periods", headers=h).json()[0]
    assert (period["month"], period["current"]) == ("2026-01", second)


def test_excluded_import_cannot_be_replaced_by_adjustments(client):
    _, h, url = owner(client)
    draft = client.post(
        url + "/drafts",
        headers=headers(h),
        files={"file": ("test.csv", b"label,amount,category\nSales,1,sales")},
        data={"month": "2026-01", "basis": "cash", "convention": "magnitudes"},
    ).json()["draft"]
    path = url + "/drafts/" + draft["id"]
    source = draft["inputs"]["lines"][0]
    source.update(included=False, reason="Wrong statement")
    data = {
        **DATA,
        "sales_control": "0",
        "net_control": "0",
        "lines": [source, dict(DATA["lines"][0], origin="adjustment", reason="Manual")],
    }
    review = client.patch(path, headers=headers(h), json=data).json()["review"]
    assert review["gaps"] == {"net_sales": "0", "net": "0"}
    assert any("CSV operating sales" in e for e in review["errors"])
    assert publish(client, path, headers(h, 2)).status_code == 422


def test_trend_scope_and_foreign_revision(client):
    _, h, url = owner(client)
    _, other, foreign = owner(client)
    first = publish(client, create(client, h, url), headers(h)).json()["id"]
    client.patch(
        url + "/settings", json={**SETUP, "zone": "UTC"}, headers=headers(h)
    ).raise_for_status()
    second = publish(client, create(client, h, url, "2026-02"), headers(h)).json()["id"]
    overview = client.get(url + "/overview", params={"compare": first}, headers=h).json()
    assert overview["bridge"] is None and "zones" in overview["reason"]
    assert [r["revision"] for r in overview["trend"]] == [second]
    assert (
        client.get(foreign + "/overview", params={"compare": first}, headers=other).status_code
        == 404
    )


def test_bounded_errors(client):
    _, h, url = owner(client)
    key = "do-not-echo" * 1000
    result = client.post(url + "/drafts", headers=headers(h), json={key: True})
    assert result.status_code == 422 and "do-not-echo" not in result.text
    assert result.headers["cache-control"] == "no-store"
    result = client.post(
        url + "/drafts",
        headers=headers(h),
        json={"month": "2026-01", "inputs": DATA | {"coverage": {key: "zero"}}},
    )
    assert result.status_code == 422 and "do-not-echo" not in result.text


def test_auth_outage_is_retryable_without_database_checkout(client, monkeypatch):
    from firebase_admin import auth
    from sqlalchemy import event

    _, h = identity()
    checkouts = []

    def watched(*_):
        checkouts.append(True)

    def unavailable(*args, **kwargs):
        raise TimeoutError("synthetic private diagnostic")

    with monkeypatch.context() as patch:
        patch.setattr(auth, "verify_id_token", unavailable)
        event.listen(app.state.engine, "checkout", watched)
        try:
            response = client.get("/api/v1/me", headers=h)
        finally:
            event.remove(app.state.engine, "checkout", watched)
    assert response.status_code == 503 and not checkouts
    assert "diagnostic" not in response.text
    assert response.headers["cache-control"] == "no-store"
    assert client.get("/api/v1/me", headers=h).status_code == 200


def test_revision_must_be_linked_and_metadata_is_database_owned(client):
    from uuid import UUID

    uid, h, b = owner(client)
    draft = create(client, h, b)
    with pytest.raises(DBAPIError) as unlinked, app.state.engine.begin() as conn:
        db = Store(conn, uid, uuid4())
        db.authorize(UUID(b.split("/")[-1]), True)
        for table, column in [
            ("periods", "lock_version"),
            ("revisions", "publication_tx"),
            ("revisions", "published_at"),
            ("write_receipts", "expires_at"),
            ("audit_events", "created_at"),
        ]:
            assert not conn.scalar(
                text("SELECT has_column_privilege(:t,:c,'INSERT')"), {"t": table, "c": column}
            )
        db.run("""INSERT INTO revisions(business_id,period_id,sequence,author,engine_version,inputs,totals)
               SELECT :b,id,1,:s,'1.0.0','{}','{}' FROM periods WHERE business_id=:b""")
    assert unlinked.value.orig.sqlstate == "23514"
    assert publish(client, draft, headers(h)).status_code == 200


def test_exhausted_pool_can_retry_without_signing_out(client, monkeypatch):
    from sqlalchemy import create_engine

    _, h, b = owner(client)
    pool = create_engine(
        os.environ["DATABASE_URL"],
        pool_size=1,
        max_overflow=0,
        pool_timeout=0.05,
        hide_parameters=True,
    )
    try:
        with monkeypatch.context() as patch:
            patch.setattr(app.state, "engine", pool)
            with pool.connect():
                response = client.get(b + "/settings", headers=h)
                assert response.status_code == 503
                assert response.headers["cache-control"] == "no-store"
                assert "retry" in response.json()["message"]
            assert client.get(b + "/settings", headers=h).status_code == 200
    finally:
        pool.dispose()
