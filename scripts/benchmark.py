"""Loopback only. Ten independent emulator owners on the running demo API."""

import os
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from time import perf_counter

import httpx
from test_api import create, headers, owner, publish
from test_outcomes import inputs


def main():
    url = "http://127.0.0.1:" + str(int(os.getenv("BENCH_PORT", "8000")))
    with (
        httpx.Client(base_url=url, timeout=30, trust_env=False) as c,
        ThreadPoolExecutor(10) as pool,
    ):
        if c.get("/api/v1/config").json().get("emulator") != "127.0.0.1:9099":
            raise RuntimeError("Require a demo emulator")

        def seed(_):
            _, h, b = owner(c)
            rid = publish(
                c, create(c, h, b, inputs=inputs(10000, 3000, 3500, 1500)), headers(h)
            ).json()["id"]
            costs = c.get(b + "/baselines/" + rid, headers=h).json()["baseline"]["costs"]
            return (
                h,
                b,
                {
                    "mode": "full",
                    "volume": "1.1",
                    "confirmed": True,
                    "baseline_revision_id": rid,
                    "lines": [{"ref": x["ref"], "driver": "fixed"} for x in costs],
                },
            )

        owners = list(pool.map(seed, range(10)))
        raw = (
            "label,amount,category\n" + "".join(f"Line {i},0.01,sales\n" for i in range(2000))
        ).encode()
        mix = (
            "item,day,quantity,returned,refunds,discounts,net\n"
            + "".join(f"Dish{i},2026-01-02,1,0,0,0,10.00\n" for i in range(500))
        ).encode()
        work = {
            "forecast": {
                "kind": "forecast",
                "as_of": "2026-01",
                "name": "Annual",
                "basis": "cash",
                "provisional": True,
            },
            "cash": {
                "kind": "cash",
                "name": "Schedule",
                "start": "2026-01-01",
                "opening_status": "estimated",
                "opening": "100000",
                "reserve": "10000",
                "events": [
                    {
                        "label": "Rent",
                        "day": "2026-01-01",
                        "frequency": "weekly",
                        "flow": "payment",
                        "amount": "100",
                    }
                    for _ in range(20)
                ],
            },
        }
        for kind in (
            "overview",
            "insights",
            "overview_and_insights",
            "previews",
            "forecast",
            "cash",
            "mix",
            "import",
        ):

            def measure(item, batch, kind=kind):
                h, b, a = item
                start = perf_counter()
                if kind in work:
                    result = c.post(b + "/workspace/previews", headers=h, json=work[kind])
                elif kind == "mix":
                    result = c.post(
                        b + "/intake/extract",
                        headers=h,
                        data={"kind": "mix"},
                        files={"file": ("example.csv", mix)},
                    )
                elif kind in ("overview", "insights"):
                    result = c.get(b + "/" + kind, headers=h)
                elif kind == "overview_and_insights":
                    # Same owner's two sequential HTTP reads, excluding rendering.
                    if c.get(b + "/overview", headers=h).status_code != 200:
                        raise RuntimeError("Overview failed")
                    result = c.get(b + "/insights", headers=h)
                elif kind == "previews":
                    result = c.post(b + "/previews", headers=h, json=a)
                else:
                    result = c.post(
                        b + "/drafts",
                        headers=headers(h),
                        files={"file": ("test.csv", raw)},
                        data={
                            "month": f"2026-{batch + 2:02}",
                            "basis": "cash",
                            "convention": "magnitudes",
                        },
                    )
                if result.status_code != 200:
                    raise RuntimeError(f"Benchmark failed {result.status_code}")
                return (perf_counter() - start) * 1000

            values = []
            for batch in range(4):
                times = list(pool.map(measure, owners, [batch] * 10))
                if batch:
                    values.extend(times)
            print(kind, "warm p95 ms", round(sorted(values)[ceil(len(values) * 0.95) - 1]))


if __name__ == "__main__":
    main()
