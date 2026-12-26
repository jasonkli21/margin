"""Prevent appending more lines after the publishing transaction commits."""

from alembic import op

revision = "002"
down_revision = "001"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE revisions ADD COLUMN publication_tx xid8 NOT NULL DEFAULT pg_current_xact_id();
    CREATE FUNCTION check_publication() RETURNS trigger
    LANGUAGE plpgsql SET search_path=pg_catalog,public AS $$
    BEGIN
      IF NOT EXISTS (SELECT 1 FROM revisions WHERE business_id=NEW.business_id
                     AND id=NEW.parent_id AND publication_tx=pg_current_xact_id()) THEN
        RAISE EXCEPTION 'sealed revision' USING ERRCODE='23514';
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER seal_statement BEFORE INSERT ON statement_lines
    FOR EACH ROW EXECUTE FUNCTION check_publication();
    """)


def downgrade() -> None:
    raise RuntimeError("Forward-only. Restore an isolated backup to reverse.")
