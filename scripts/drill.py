"""Synthetic-only restore rehearsal. Use three new, dedicated databases in a demo container."""

import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from margin.adapters.store import Store
from margin.http.main import app
from recovery import capture, replay
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from test_api import SETUP, headers
from test_api import owner as restaurant
from test_owner_cycle import seed_restaurant
from test_workspace import checked


def docker(*args, raw=None):
    return subprocess.run(
        ["docker", "exec", "-i", os.environ["DRILL_CONTAINER"], *args],
        input=raw,
        stdout=subprocess.PIPE,
        check=True,
    ).stdout


def run(folder):
    if (
        not __debug__
        or os.environ["APP_ENV"] != "local"
        or os.environ["FIREBASE_PROJECT_ID"] != "demo-margin"
    ):
        raise ValueError("Use a synthetic demo")
    for key in ("DATABASE_URL", "MIGRATION_URL", "MAINTENANCE_URL"):
        url = make_url(os.environ[key])
        if url.host != "127.0.0.1" or url.database != "phase3fresh":
            raise ValueError("Use the dedicated drill database")
    owner = create_engine(os.environ["MIGRATION_URL"], hide_parameters=True)
    with owner.connect() as conn:
        assert not conn.scalar(text("SELECT count(*) FROM businesses"))
        assert not conn.scalar(text("SELECT count(*) FROM deletion_jobs"))
    with TestClient(app) as c:
        uid, h, url = restaurant(c)
        seed_restaurant(c, uid, h, url)
        control_uid, other, control = restaurant(c)
        paths = seed_restaurant(c, control_uid, other, control)
        versions = sum(path.startswith("/workspace/") for path in paths)
        expected = [checked(c.get(control + path, headers=other)) for path in paths]
        snapshot = perf_counter()
        backup = docker("pg_dump", "-Fc", "-U", "postgres", "phase3fresh")
        assert (
            c.request("DELETE", url, headers=headers(h), json={"name": SETUP["name"]}).status_code
            == 202
        )
        assert c.get(url + "/settings", headers=h).status_code == 401
    maintenance = create_engine(os.environ["MAINTENANCE_URL"], hide_parameters=True)
    with maintenance.begin() as conn:
        assert conn.scalar(text("SELECT pending FROM retention(false)")) == 1
        first = conn.scalar(text("SELECT ticket FROM claim_deletion()"))
        assert first and not conn.scalar(text("SELECT ticket FROM claim_deletion()"))
    # Simulate a worker dying before contacting Firebase.
    with owner.begin() as conn:
        conn.execute(
            text("UPDATE deletion_jobs SET next_try=now()-interval '1 second' WHERE claim=:ticket"),
            {"ticket": first},
        )
    with maintenance.begin() as conn:
        assert not conn.scalar(text("SELECT finish_deletion(:ticket)"), {"ticket": first})
    environment = {
        k: v for k, v in os.environ.items() if k not in {"DATABASE_URL", "MIGRATION_URL"}
    }
    for _ in range(2):
        subprocess.run(
            [sys.executable, "-m", "margin.maintenance", "--apply"], check=True, env=environment
        )
    with owner.connect() as conn:
        assert (
            conn.scalar(text("SELECT attempts FROM deletion_jobs WHERE finished_at IS NOT NULL"))
            == 2
        )
        assert not conn.scalar(text("SELECT count(*) FROM users WHERE subject=:uid"), {"uid": uid})
    fence = datetime.now(UTC)
    path = folder / "independent.json"
    digest = capture(path)
    # Verify a backup taken after purge independently of the pre-closure copy.
    after = docker("pg_dump", "-Fc", "-U", "postgres", "phase3fresh")
    docker("pg_restore", "--exit-on-error", "-U", "postgres", "-d", "phase4after", raw=after)
    original = os.environ["MIGRATION_URL"]
    os.environ["MIGRATION_URL"] = original.replace("/phase3fresh", "/phase4after")
    assert replay(path, digest, fence) == 1
    with create_engine(
        os.environ["MIGRATION_URL"], hide_parameters=True, poolclass=NullPool
    ).connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM workspace_versions")) == versions
        assert not conn.scalar(
            text("SELECT count(*) FROM workspace_versions WHERE business_id=:b"),
            {"b": url.split("/")[-1]},
        )
    os.environ["MIGRATION_URL"] = original
    start = perf_counter()
    docker("pg_restore", "--exit-on-error", "-U", "postgres", "-d", "phase3restore", raw=backup)
    for key in ("DATABASE_URL", "MIGRATION_URL"):
        os.environ[key] = os.environ[key].replace("/phase3fresh", "/phase3restore")
    # Revoking CONNECT alone does not close existing client sessions.
    with create_engine(
        os.environ["MIGRATION_URL"], hide_parameters=True, poolclass=NullPool
    ).connect() as other_session:
        assert other_session.scalar(text("SELECT 1"))
        with pytest.raises(ValueError, match="quarantined"):
            replay(path, digest, fence)
    with pytest.raises(FileNotFoundError):
        replay(folder / "missing", digest, fence)
    with pytest.raises(ValueError):
        replay(path, digest, fence + timedelta(days=1))

    def altered(jobs):
        changed = folder / "altered.json"
        data = json.loads(path.read_bytes())
        raw = json.dumps(data | {"jobs": jobs}).encode()
        changed.write_bytes(raw)
        return replay(changed, hashlib.sha256(raw).hexdigest(), fence)

    jobs = json.loads(path.read_bytes())["jobs"]
    with pytest.raises(TypeError, match="Invalid ledger"):
        altered({})
    with pytest.raises(ValueError, match="Duplicate"):
        altered(jobs * 2)
    assert replay(path, digest, fence) == 1
    with pytest.raises(ValueError, match="Conflicting"):
        altered([jobs[0] | {"receipt": str(uuid4())}])
    with pytest.raises(ValueError, match="Conflicting"):
        altered([jobs[0] | {"finished_at": jobs[0]["requested_at"]}])
    assert replay(path, digest, fence) == 1
    restored = create_engine(os.environ["MIGRATION_URL"], hide_parameters=True)
    with restored.connect() as conn:
        assert conn.scalar(text("SELECT finished_at FROM deletion_jobs")) == datetime.fromisoformat(
            jobs[0]["finished_at"]
        )
        for table in conn.execute(
            text("""SELECT table_name FROM information_schema.columns
          WHERE table_schema='public' AND column_name='business_id' AND table_name<>'deletion_jobs'""")
        ).scalars():
            assert not conn.scalar(
                text(f'SELECT count(*) FROM "{table}" WHERE business_id=:bid'),
                {"bid": url.split("/")[-1]},
            )
    docker(
        "psql",
        "-U",
        "postgres",
        "-d",
        "postgres",
        "-c",
        "GRANT CONNECT ON DATABASE phase3restore TO margin_runtime",
    )
    with TestClient(app) as c:
        assert c.get(url + "/settings", headers=h).status_code == 401
        assert [c.get(control + path, headers=other).json() for path in paths] == expected
        with app.state.engine.begin() as conn:
            scoped = Store(conn, uid, uuid4())
            assert scoped.one("SELECT closed_owner() AS closed")["closed"]
            assert not scoped.rows(
                "SELECT * FROM memberships WHERE business_id=:bid", bid=UUID(url.split("/")[-1])
            )
    print(
        f"snapshot age at recovery {start - snapshot:.2f}s, restore and verification {perf_counter() - start:.2f}s"
    )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        run(Path(tmp))
