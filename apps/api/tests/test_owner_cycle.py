"""Trace one restaurant across products. All expectations are independent cents."""

import csv
import io
import json
from uuid import uuid4
from zipfile import ZipFile

from test_api import SETUP, client, create, headers, owner, publish  # noqa: F401
from test_decisions import preview as decision
from test_outcomes import inputs
from test_workspace import CASH, PLAN, checked, preview, save


def decisions(c, h, b, jan):
    costs = checked(c.get(b + "/baselines/" + jan, headers=h))["baseline"]["costs"]
    full = {
        "mode": "full",
        "baseline_revision_id": jan,
        "confirmed": True,
        "volume": "1.1",
        "lines": [
            {"ref": x["ref"], "driver": "volume" if x["category"] == "cogs" else "fixed"}
            for x in costs
        ],
    }
    base = checked(c.post(b + "/previews", json=full, headers=h))["result"]
    assert base["contribution_percent"] == "70.0"
    assert base["required"]["sales_cents"] == "1428572"
    for line, cost in zip(full["lines"], costs, strict=True):
        if cost["category"] == "labor":
            line["change_cents"] = "50000"
    shift = {
        "mode": "incremental",
        "baseline_revision_id": jan,
        "new_sales_cents": "500000",
        "contribution_rate": "0.55",
        "fixed_change_cents": "200000",
        "lost_contribution_cents": "25000",
    }

    def plan(data, name):
        body = decision(c, h, b, data) | {"name": name, "target_month": "2026-02"}
        return checked(c.post(b + "/plans", headers=headers(h), json=body))

    v = plan(full, "More covers")
    s = plan(shift, "Additional shift")
    assert v["preview"]["result"]["profit_cents"] == "490000"
    result = s["preview"]["result"]
    assert (
        result["profit_delta_cents"],
        result["profit_cents"],
        result["required"]["sales_cents"],
    ) == ("50000", "450000", "409091")
    return v, s


def import_target(c, h, b):
    raw = b"""account_key,label,amount,category
sales,Sales,21500,sales
cogs,Ingredients,6350,cogs
labor,Payroll,7650,labor
occupancy,Rent,3000,occupancy
other,Marketing,200,other
"""
    draft = checked(
        c.post(
            b + "/drafts",
            headers=headers(h),
            files={"file": ("monthly.csv", raw)},
            data={"month": "2026-02", "basis": "cash", "convention": "magnitudes"},
        )
    )["draft"]
    path = b + "/drafts/" + draft["id"]
    data = draft["inputs"] | {
        "attested": True,
        "sales_control": "2150000",
        "net_control": "430000",
        "coverage": {"utilities": "zero", "employer": "zero"},
    }
    checked(c.patch(path, headers=headers(h), json=data))
    return checked(publish(c, path, headers(h, 2), save=True))["id"]


def menu_and_cash(c, h, b):
    pack = {
        "kind": "ingredient",
        "supplier": "Garden",
        "product": "Tomatoes",
        "ingredient": "Tomatoes",
        "unit": "kg",
        "packs": "1",
        "size": "4",
        "usable_percent": "75",
        "cost": "3000",
        "effective": "2026-01-01",
        "portions": "80",
    }
    save(c, h, b, pack)
    dish = save(
        c,
        h,
        b,
        {
            "kind": "recipe",
            "name": "Soup",
            "price": "800",
            "portions": "1",
            "effective": "2026-02-01",
            "ingredients": [{"ingredient": "Tomatoes", "amount": "125", "unit": "g"}],
        },
    )
    assert dish["result"]["food"] == "125"
    raw = b"""supplier,number,issued,due,tax,freight,fees,credits,total,description,quantity,size,unit,unit_price
Garden,101,2026-03-01,2026-03-15,0,0,0,0,36,Tomatoes,1,4,kg,36
"""

    def review():
        bill = checked(
            c.post(
                b + "/intake/extract",
                headers=h,
                data={"kind": "invoice"},
                files={"file": ("bill.csv", raw)},
            )
        )["invoice"]
        bill["items"][0].update(ingredient="Tomatoes", usable_percent="75", approved=True)
        return bill | {"obligation": True, "portions": "80", "due": "2026-03-16"}

    invoice = review()
    bill = save(c, h, b, invoice)
    impact = bill["result"]["impacts"][0]
    assert (impact["after"]["food"], impact["period_change"]) == ("150", "-2000")
    duplicate = save(c, h, b, review())
    assert duplicate["duplicate"] and duplicate["id"] == bill["id"]
    report = save(
        c,
        h,
        b,
        {
            "kind": "mix",
            "month": "2026-03",
            "name": "Counter",
            "sales": [
                {
                    "item": "Soup",
                    "day": "2026-03-02",
                    "recipe": "Soup",
                    "quantity": "81",
                    "returned": "1",
                    "refunds": "800",
                    "discounts": "0",
                },
                {
                    "item": "Special",
                    "day": "2026-03-02",
                    "quantity": "1",
                    "returned": "0",
                    "refunds": "0",
                    "discounts": "0",
                    "net": "950",
                },
            ],
        },
    )
    assert report["result"]["food"] == "12000" and report["result"]["contribution"] is None
    payment = {"label": "Payroll", "day": "2026-03-02", "flow": "payment", "amount": "500000"}
    receipt = {"label": "Deposit", "day": "2026-03-06", "flow": "receipt", "amount": "400000"}
    linked = {
        "label": "Garden",
        "day": "2026-03-16",
        "flow": "payment",
        "amount": "3600",
        "invoice": bill["id"],
    }
    data = CASH | {"opening": "600000", "reserve": "250000", "events": [payment, receipt, linked]}
    original = save(c, h, b, data)
    result = original["result"]
    assert (result["weeks"][0]["closing"], result["low"], result["below"], result["gap"]) == (
        "500000",
        "100000",
        "2026-03-02",
        "150000",
    )
    sheet = c.get(b + "/export?scope=workspace&versions=" + original["id"], headers=h)
    rows = list(csv.reader(io.StringIO(sheet.text)))
    assert ["cash.result.flows[0].signed", "-500000"] in rows
    assert ["2026-03-02", "Payroll", "-500000", "False", ""] in rows
    assert len(result["days"]) == 91
    assert all(
        a["closing"] == z["opening"]
        for a, z in zip(result["days"][:-1], result["days"][1:], strict=True)
    )
    early = save(
        c,
        h,
        b,
        data
        | {
            "name": "Early",
            "alternative_to": original["id"],
            "events": [payment, receipt | {"day": "2026-03-01"}, linked],
        },
    )
    assert early["result"]["below"] is None and early["result"]["days"][-1]["closing"] == "496400"
    later = preview(c, h, b, data | {"events": [*data["events"], payment | {"day": "2026-04-02"}]})[
        "result"
    ]
    assert (later["below"], later["gap_day"], later["gap"]) == (
        "2026-03-02",
        "2026-04-02",
        "253600",
    )
    paid = save(c, h, b, invoice | {"status": "paid", "obligation": False})
    assert paid["previous_id"] == bill["id"]
    assert c.post(b + "/workspace/previews", headers=h, json=data).status_code == 409
    for row in (dish, report, bill, original):
        assert checked(c.get(b + "/workspace/" + row["id"], headers=h)) == row


def seed_restaurant(c, uid, h, b):
    """Used by the recovery drill to exercise the same reviewed snapshots."""
    manual = inputs(20000, 6000, 7000, 3000)
    for line in manual["lines"]:
        line["key"] = line["category"]
    jan = checked(publish(c, create(c, h, b, inputs=manual), headers(h)))["id"]
    v, s = decisions(c, h, b, jan)
    monthly = PLAN | {"as_of": "2026-01", "provisional": True}
    forecast = save(c, h, b, monthly)
    budget = save(
        c,
        h,
        b,
        monthly
        | {
            "kind": "budget",
            "method": "copy",
            "source": forecast["id"],
            "edits": [
                {"month": "2026-02", "group": g, "mode": "override", "amount": a}
                for g, a in [("sales", "2200000"), ("cogs", "660000"), ("labor", "750000")]
            ],
        },
    )
    feb = import_target(c, h, b)
    path = b + "/outcomes/" + v["id"]
    result = checked(c.get(path, headers=h))["outcome"]
    assert result["baseline_change"] == "30000" and result["summary"][0]["difference"] == "-60000"
    assert sorted(int(x["impact"]) for x in result["effects"] if int(x["impact"])) == [
        -50000,
        -20000,
        -15000,
        25000,
    ]
    assert (
        checked(c.get(b + "/outcomes/" + s["id"], headers=h))["outcome"]["summary"][0]["difference"]
        == "-20000"
    )
    answer = {"version_id": v["id"], "revision_id": feb, "status": "Implemented"}
    review = checked(c.post(b + "/reviews", headers=headers(h), json=answer))["id"]
    link = b + "/export?scope=comparison&versions=" + v["id"] + "&review=" + review
    download = c.get(link, headers=h)
    rows = list(csv.reader(io.StringIO(download.text)))
    assert ["Reported profit change from baseline cents", "30000"] in rows
    assert ["Operating profit", "490000", "430000", "-60000", "-60000"] in rows
    compare = {"kind": "tracking", "name": "Review", "plans": [forecast["id"], budget["id"]]}
    frozen = save(c, h, b, compare)
    assert frozen["result"]["monthly"]["Actual vs budget"][0]["gap"] == "-60000"
    assert len(frozen["result"]["missing"]) == 11

    def insights():
        return checked(c.get(b + "/insights", headers=h))["items"]

    key = next(k for k, item in insights().items() if item["code"] == "budget")
    save(c, h, b, {"kind": "dismiss", "evidence": key})
    assert key not in insights()
    edit = create(c, h, b, "2026-02", base=feb)
    update = checked(c.get(edit, headers=h))["inputs"]
    update["attested"] = True
    update["lines"].append(
        {
            "origin": "adjustment",
            "category": "occupancy",
            "label": "Rent",
            "source": "12500",
            "reason": "Missing charge",
        }
    )
    amended = checked(c.patch(edit, headers=headers(h), json=update))
    assert amended["review"]["totals"]["amounts"]["profit"] == "417500"
    checked(publish(c, edit, headers(h, 2), feb))
    assert checked(c.get(path, headers=h))["outcome"]["summary"][0]["difference"] == "-72500"
    assert any(k != key and x["impact"] == "-72500" for k, x in insights().items())
    assert preview(c, h, b, compare)["result"]["monthly"]["Actual vs budget"][0]["gap"] == "-72500"
    assert checked(c.get(b + "/workspace/" + frozen["id"], headers=h)) == frozen
    refreshed = save(c, h, b, monthly | {"as_of": "2026-02"})
    assert refreshed["previous_id"] == forecast["id"]
    assert checked(c.get(b + "/workspace/" + forecast["id"], headers=h)) == forecast
    edit = create(c, h, b, base=jan)
    manual["lines"][-1]["source"] = "310000"
    checked(c.patch(edit, headers=headers(h), json=manual))
    new = checked(publish(c, edit, headers(h, 2), jan))["id"]
    plan = b + "/plans/" + s["plan_id"]
    assert checked(c.get(plan, headers=h))["current_revision"] == new
    body = decision(c, h, b, s["preview"]["inputs"] | {"baseline_revision_id": new}) | {
        "target_month": "2026-02",
        "rebase_from": s["id"],
    }
    rebased = checked(c.post(plan + "/versions", headers=headers(h), json=body))
    assert (
        rebased["previous_id"] == s["id"]
        and rebased["preview"]["result"]["profit_cents"] == "440000"
    )
    assert checked(c.get(path + "?review=" + review, headers=h))["outcome"] == result
    assert c.get(link, headers=h).content == download.content
    before = checked(c.get(b + "/periods", headers=h))
    menu_and_cash(c, h, b)
    assert checked(c.get(b + "/periods", headers=h)) == before
    rule = {
        "id": str(uuid4()),
        "key": "rent",
        "label": "Rent",
        "category": "occupancy",
        "cents": "312500",
        "starts": "2026-03",
    }
    checked(c.put(b + "/recurring-rules", headers=headers(h), json={"version": 1, "items": [rule]}))
    create(c, h, b, "2026-03")
    with ZipFile(io.BytesIO(c.get(b + "/export?scope=account", headers=h).content)) as z:
        files = json.loads(z.read("manifest.json"))["files"]
        for name, meta in files.items():
            raw = z.read(name)
            assert uid.encode() not in raw and len(json.loads(raw)) == meta["count"]
        lines = json.loads(z.read("statement_lines.json"))
        assert [(x["parent_id"], x["position"]) for x in lines] == sorted(
            (x["parent_id"], x["position"]) for x in lines
        )
        work = json.loads(z.read("workspace_versions.json"))
        assert {x["kind"] for x in work} == {
            "forecast",
            "budget",
            "tracking",
            "dismiss",
            "ingredient",
            "recipe",
            "invoice",
            "mix",
            "cash",
        }
        assert work[1]["inputs"]["source"] == work[0]["id"] == forecast["id"]
        assert files["revisions.json"]["count"] == 4 and files["plan_versions.json"]["count"] == 3
        assert files["drafts.json"]["count"] == files["recurring_rules.json"]["count"] == 1
    return [
        "/overview",
        "/settings",
        "/plans/" + v["plan_id"],
        "/outcomes/" + v["id"] + "?review=" + review,
        "/workspace",
        *["/workspace/" + x["id"] for x in work],
    ]


def test_owner_cycle(client):  # noqa: F811
    c = client
    uid, h, b = owner(c)
    _, other, control = owner(c)
    untouched = checked(c.get(control + "/workspace", headers=other))
    paths = seed_restaurant(c, uid, h, b)
    for url in [*paths, "/export?scope=account"]:
        assert c.get(b + url, headers=other).status_code == 404
    key = headers(h)

    def close():
        return c.request("DELETE", b, headers=key, json={"name": SETUP["name"]})

    receipt = close()
    assert receipt.status_code == 202 and close().json() == receipt.json()
    assert c.get(b + "/workspace", headers=h).status_code == 401
    assert checked(c.get(control + "/workspace", headers=other)) == untouched
