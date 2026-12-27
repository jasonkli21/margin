"""Fail closed on missing tenant policies or excessive web privileges."""

from sqlalchemy import Connection, text

# Keep this inventory explicit. pg_class alone cannot identify a missing table.
TABLES = [
    "users",
    "businesses",
    "memberships",
    "locations",
    "accounts",
    "mapping_versions",
    "recurring_rules",
    "periods",
    "drafts",
    "draft_lines",
    "revisions",
    "statement_lines",
    "audit_events",
    "write_receipts",
    "plans",
    "plan_versions",
    "outcome_reviews",
    "pilot_events",
    "deletion_jobs",
    "workspace_versions",
]

# All other columns must be immutable to the service.
UPDATES = {
    "businesses": ["name", "zone", "basis", "version", "rules_version"],
    "locations": ["name", "zone"],
    "periods": ["current_revision_id", "lock_version"],
    "drafts": ["inputs", "version", "updated_at"],
    "plans": ["current_id", "version"],
}
PROTECTED_INSERTS = {
    "periods": ["id", "current_revision_id", "lock_version"],
    "revisions": ["publication_tx", "published_at"],
    "write_receipts": ["expires_at"],
    "audit_events": ["created_at"],
    "plans": ["current_id", "version"],
    "plan_versions": ["created_tx", "created_at"],
    "workspace_versions": ["ordinal", "created_at"],
    "outcome_reviews": ["id", "reviewed_at"],
    "pilot_events": ["occurred_at"],
}


def check_runtime(conn: Connection) -> None:
    if not conn.scalar(
        text("""
        SELECT current_user='margin_runtime' AND NOT rolsuper AND NOT rolbypassrls
          AND NOT rolcreaterole AND NOT rolcreatedb AND NOT rolreplication
          AND NOT has_schema_privilege('public','CREATE')
          AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)
          AND NOT has_function_privilege('public.claim_deletion()','EXECUTE')
          AND NOT has_function_privilege('public.finish_deletion(uuid)','EXECUTE')
          AND NOT has_function_privilege('public.retention(boolean)','EXECUTE')
          AND NOT has_any_column_privilege('public.deletion_jobs','SELECT')
        FROM pg_roles r WHERE rolname=current_user
    """)
    ):
        raise RuntimeError("Restricted runtime role required")
    rows = conn.execute(
        text("""
        SELECT c.relname, c.relforcerowsecurity AND row_security_active(c.oid)
               AND NOT has_table_privilege(c.oid,'TRUNCATE,TRIGGER')
               AND (c.relname IN ('drafts','draft_lines') OR NOT has_table_privilege(c.oid,'DELETE')),
               array_agg(a.attname) FILTER (WHERE has_column_privilege(c.oid,a.attnum,'UPDATE')),
               array_agg(a.attname) FILTER (WHERE has_column_privilege(c.oid,a.attnum,'INSERT'))
        FROM pg_class c JOIN pg_attribute a ON a.attrelid=c.oid
        WHERE c.relnamespace='public'::regnamespace AND c.relname=ANY(:tables)
          AND a.attnum>0 AND NOT a.attisdropped
        GROUP BY c.oid
    """),
        {"tables": TABLES},
    ).all()
    if len(rows) != len(TABLES):
        raise RuntimeError("Missing protected table")
    for name, restricted, updates, inserts in rows:
        if (
            not restricted
            or set(updates or []) != set(UPDATES.get(name, []))
            or (
                inserts
                and name in ("users", "memberships", "businesses", "locations", "deletion_jobs")
            )
            or set(inserts or []).intersection(PROTECTED_INSERTS.get(name, []))
        ):
            raise RuntimeError("Restricted runtime grants and forced row security required")
