"""Offline deletion checkpoints. Keep checkpoint and trusted digest outside the backup."""

import argparse
import hashlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from margin.adapters.config import database_url
from sqlalchemy import create_engine, text


def capture(path: Path) -> str:
    with create_engine(database_url("MIGRATION_URL"), hide_parameters=True).begin() as conn:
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
    if (
        not fence <= when <= datetime.now(UTC)
        or any(not job["finished_at"] for job in evidence["jobs"])
        or evidence["source"] != os.environ["FIREBASE_PROJECT_ID"]
    ):
        raise ValueError("Stale or foreign checkpoint")
    with create_engine(database_url("MIGRATION_URL"), hide_parameters=True).begin() as conn:
        if conn.scalar(
            text("SELECT has_database_privilege('margin_runtime',current_database(),'CONNECT')")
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
            else:
                conn.execute(
                    text("""UPDATE deletion_jobs SET finished_at=coalesce(finished_at,now())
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
