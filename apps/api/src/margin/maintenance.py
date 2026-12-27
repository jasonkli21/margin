"""Run as a separate scheduler job. No web or migration credential required."""

import argparse
import sys

from firebase_admin import auth
from sqlalchemy import Engine, create_engine, text

from margin.adapters.auth import firebase
from margin.adapters.config import database_url


def remove_identity(uid: str) -> None:
    try:
        auth.revoke_refresh_tokens(uid)
        auth.delete_user(uid)
    except auth.UserNotFoundError:
        # Retrying after a crash between provider deletion and SQL commit.
        return


def work(engine: Engine, apply: bool) -> bool:
    with engine.begin() as conn:
        if not conn.scalar(
            text("""SELECT current_user='margin_maintenance' AND NOT rolsuper
          AND NOT rolbypassrls AND NOT pg_has_role(current_user,'margin_migrate','MEMBER')
          AND NOT rolcreaterole AND NOT rolcreatedb AND NOT rolreplication
          AND NOT pg_has_role(current_user,'margin_runtime','MEMBER')
          AND NOT has_schema_privilege('public','CREATE')
          AND NOT EXISTS (SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
              WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f')
              AND (has_any_column_privilege(c.oid,'SELECT,INSERT,UPDATE,REFERENCES')
                   OR has_table_privilege(c.oid,'DELETE,TRUNCATE,TRIGGER')))
          FROM pg_roles WHERE rolname=current_user""")
        ):
            raise RuntimeError("Restricted maintenance role required")
        counts = (
            conn.execute(text("SELECT * FROM retention(:apply)"), {"apply": apply}).mappings().one()
        )
        print(dict(counts))
    ok = not counts["overdue"]
    if apply and counts["pending"]:
        firebase()
        for _ in range(min(100, counts["pending"])):
            with engine.begin() as conn:
                job = conn.execute(text("SELECT * FROM claim_deletion()")).mappings().first()
            if not job:
                break
            try:
                remove_identity(job["uid"])
                with engine.begin() as conn:
                    if not conn.scalar(
                        text("SELECT finish_deletion(:ticket)"), {"ticket": job["ticket"]}
                    ):
                        raise RuntimeError("Expired claim")
            except Exception:  # noqa: BLE001 - redact provider and driver diagnostics
                print("Deletion failed. Check provider and retry queue.", file=sys.stderr)
                ok = False
    return ok


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        engine = create_engine(database_url("MAINTENANCE_URL"), hide_parameters=True)
        return 0 if work(engine, args.apply) else 1
    except Exception:  # noqa: BLE001 - redact provider and driver diagnostics
        print("Maintenance failed. Keep pending jobs and investigate.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
