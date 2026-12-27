"""Offline deletion checkpoints. Keep checkpoint and trusted digest outside the backup."""

import argparse
import hashlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from margin.adapters.config import database_url
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool


def capture(path: Path) -> str:
    with create_engine(
        database_url("MIGRATION_URL"), hide_parameters=True, poolclass=NullPool
    ).begin() as conn:
        conn.execute(text("LOCK TABLE deletion_jobs IN SHARE MODE"))
        stamp = conn.scalar(text("SELECT clock_timestamp()"))
        rows = conn.execute(
            text("""SELECT business_id,fingerprint,receipt,requested_at,finished_at
          FROM deletion_jobs ORDER BY business_id""")
        ).mappings()
        raw = json.dumps(
            {
                "source": os.environ["FIREBASE_PROJECT_ID"],
                "at": stamp,
                "jobs": [dict(row) for row in rows],
            },
            default=str,
        ).encode()
    with path.open("xb") as file:
        os.fchmod(file.fileno(), 0o600)
        file.write(raw)
    return hashlib.sha256(raw).hexdigest()


def replay(path: Path, digest: str, fence: datetime) -> int:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Wrong checkpoint")
    evidence = json.loads(raw)
    when = datetime.fromisoformat(evidence["at"])
    jobs = evidence["jobs"]
    if not isinstance(jobs, list):
        raise TypeError("Invalid ledger")
    for field in ("business_id", "receipt", "fingerprint"):
        if len({item[field] for item in jobs}) != len(jobs):
            raise ValueError("Duplicate deletion evidence")
    for job in jobs:
        if (
            not job["finished_at"]
            or not datetime.fromisoformat(job["requested_at"])
            <= datetime.fromisoformat(job["finished_at"])
            <= when
            or str(UUID(job["business_id"])) != job["business_id"]
            or str(UUID(job["receipt"])) != job["receipt"]
            or len(job["fingerprint"]) != 64
            or bytes.fromhex(job["fingerprint"]).hex() != job["fingerprint"]
        ):
            raise ValueError("Invalid deletion evidence")
    if (
        not fence <= when <= datetime.now(UTC)
        or evidence["source"] != os.environ["FIREBASE_PROJECT_ID"]
    ):
        raise ValueError("Stale or foreign checkpoint")
    with create_engine(
        database_url("MIGRATION_URL"), hide_parameters=True, poolclass=NullPool
    ).begin() as conn:
        if conn.scalar(
            text("""SELECT EXISTS(SELECT FROM pg_roles WHERE rolname IN ('margin_runtime','margin_maintenance')
                    AND has_database_privilege(oid,current_database(),'CONNECT'))
                OR EXISTS(SELECT FROM pg_stat_activity WHERE datname=current_database()
                    AND pid<>pg_backend_pid())""")
        ):
            raise ValueError("Restore must remain quarantined")
        conn.execute(text("LOCK TABLE deletion_jobs,memberships IN ACCESS EXCLUSIVE MODE"))
        for item in evidence["jobs"]:
            # A backup may predate the account itself. Keep its tombstone anyway.
            params = {**item, "key": uuid4(), "ticket": uuid4()}
            conn.execute(
                text("""INSERT INTO deletion_jobs(business_id,fingerprint,receipt,requested_at,request_key)
              VALUES(:business_id,:fingerprint,:receipt,:requested_at,:key) ON CONFLICT(business_id) DO NOTHING"""),
                params,
            )
            if not conn.scalar(
                text("""SELECT EXISTS(SELECT FROM deletion_jobs WHERE business_id=:business_id
                AND fingerprint=:fingerprint AND receipt=:receipt AND requested_at=:requested_at
                AND (finished_at IS NULL OR finished_at=:finished_at))"""),
                params,
            ):
                raise ValueError("Conflicting deletion evidence")
            conn.execute(
                text("""UPDATE memberships SET active=false WHERE business_id=:business_id
              AND encode(sha256(convert_to(subject,'UTF8')),'hex')=:fingerprint"""),
                params,
            )
            if conn.scalar(
                text("SELECT count(*) FROM memberships WHERE business_id=:business_id"), params
            ):
                conn.execute(
                    text("""UPDATE deletion_jobs SET claim=:ticket,next_try=now()+interval '1 hour'
                   WHERE business_id=:business_id AND fingerprint=:fingerprint"""),
                    params,
                )
                if not conn.scalar(text("SELECT finish_deletion(:ticket)"), params):
                    raise ValueError("Replay mismatch")
            # Preserve the independently attested completion time, not the
            # time of this replay. This also covers backups predating signup.
            conn.execute(
                text("""UPDATE deletion_jobs SET finished_at=:finished_at
                WHERE business_id=:business_id AND fingerprint=:fingerprint"""),
                params,
            )
        if conn.scalar(
            text("""SELECT EXISTS(SELECT FROM deletion_jobs j LEFT JOIN businesses b USING(business_id)
            LEFT JOIN users u ON j.fingerprint=encode(sha256(convert_to(u.subject,'UTF8')),'hex')
            WHERE b.business_id IS NOT NULL OR u.id IS NOT NULL OR j.finished_at IS NULL)""")
        ):
            raise ValueError("Residual access")
        actual = {
            str(b): f
            for b, f in conn.execute(text("SELECT business_id,fingerprint FROM deletion_jobs"))
        }
        if actual != {x["business_id"]: x["fingerprint"] for x in evidence["jobs"]}:
            raise ValueError("Deletion ledger mismatch")
    return len(actual)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["capture", "replay"])
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "capture":
            print(capture(args.path))
        else:
            print(
                "Replayed",
                replay(
                    args.path,
                    os.environ["CHECKPOINT_SHA256"],
                    datetime.fromisoformat(os.environ["WRITES_FENCED_AT"]),
                ),
            )
    except Exception:  # noqa: BLE001 - no raw recovery errors in operator logs
        sys.exit("Recovery checkpoint failed. Keep access disabled.")
