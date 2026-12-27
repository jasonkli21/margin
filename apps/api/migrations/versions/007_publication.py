"""Reserve publication metadata for PostgreSQL and require a linked revision."""

from alembic import op

revision = "007"
down_revision = "006"


def upgrade() -> None:
    op.execute("""
    REVOKE INSERT ON revisions, periods, write_receipts, audit_events FROM margin_runtime;
    GRANT INSERT (business_id,id,period_id,sequence,author,replaces_id,engine_version,source_hash,inputs,totals)
        ON revisions TO margin_runtime;
    GRANT INSERT (business_id,location_id,month) ON periods TO margin_runtime;
    GRANT INSERT (business_id,actor,operation,key,request_hash,result_id,response)
        ON write_receipts TO margin_runtime;
    GRANT INSERT (business_id,actor,action,object_id,previous_id,request_id)
        ON audit_events TO margin_runtime;

    -- Existing history is untouched. Like plan versions, new revisions must
    -- reach the forward-only pointer before the publishing transaction commits.
    CREATE FUNCTION check_revision_link() RETURNS trigger
    LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
    BEGIN
      IF NOT EXISTS (SELECT FROM periods p WHERE p.business_id=NEW.business_id
         AND p.id=NEW.period_id AND p.lock_version>=NEW.sequence AND NEW.sequence>0) THEN
        RAISE EXCEPTION 'unpublished revision' USING ERRCODE='23514';
      END IF;
      RETURN NULL;
    END $$;
    CREATE CONSTRAINT TRIGGER revision_link AFTER INSERT ON revisions
      DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_revision_link();

    -- Restored publication_tx values belong to the original cluster. A matching
    -- transaction number alone must never reopen a historical statement.
    CREATE OR REPLACE FUNCTION check_publication() RETURNS trigger
    LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
    BEGIN
      IF NOT EXISTS (
        SELECT FROM revisions r JOIN periods p
          ON p.business_id=r.business_id AND p.id=r.period_id
        WHERE r.business_id=NEW.business_id AND r.id=NEW.parent_id
          AND r.publication_tx=pg_current_xact_id() AND r.sequence=p.lock_version+1
      ) THEN
        RAISE EXCEPTION 'sealed revision' USING ERRCODE='23514';
      END IF;
      RETURN NEW;
    END $$;
    """)


def downgrade() -> None:
    raise RuntimeError("Forward-only. Restore an isolated backup to reverse.")
