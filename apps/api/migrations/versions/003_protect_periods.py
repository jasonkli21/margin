"""Restrict the runtime role to forward publication within an immutable period."""

from alembic import op

revision = "003"
down_revision = "002"


def upgrade() -> None:
    op.execute("""
    ALTER FUNCTION public.create_business(text,text,text)
      SET search_path = pg_catalog, public, pg_temp;
    ALTER FUNCTION public.check_publication()
      SET search_path = pg_catalog, public, pg_temp;

    REVOKE UPDATE ON periods, drafts FROM margin_runtime;
    GRANT UPDATE(current_revision_id, lock_version) ON periods TO margin_runtime;
    GRANT UPDATE(inputs, version, updated_at) ON drafts TO margin_runtime;

    CREATE FUNCTION public.advance_period() RETURNS trigger
    LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
    BEGIN
      IF NEW.lock_version <> OLD.lock_version + 1 OR NOT EXISTS (
        SELECT 1 FROM public.revisions r
        WHERE r.business_id=OLD.business_id AND r.period_id=OLD.id
          AND r.id=NEW.current_revision_id AND r.sequence=NEW.lock_version
          AND r.replaces_id IS NOT DISTINCT FROM OLD.current_revision_id
          AND r.publication_tx=pg_current_xact_id()
      ) THEN
        RAISE EXCEPTION 'invalid publication' USING ERRCODE='23514';
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER advance_period BEFORE UPDATE ON periods
      FOR EACH ROW EXECUTE FUNCTION public.advance_period();
    """)


def downgrade() -> None:
    raise RuntimeError("Forward-only. Restore an isolated backup to reverse.")
