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
        for kind in ("overview", "previews", "import"):

            def measure(item, batch, kind=kind):
                h, b, a = item
                start = perf_counter()
                if kind == "overview":
                    result = c.get(b + "/overview", headers=h)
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
