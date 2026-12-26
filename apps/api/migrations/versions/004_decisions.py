"""Immutable alternatives and forward-only version pointers."""

from alembic import op

revision = "004"
down_revision = "003"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE plans (
      business_id uuid REFERENCES businesses, id uuid,
      current_id uuid, version integer NOT NULL DEFAULT 0,
      PRIMARY KEY(business_id,id)
    );
    CREATE TABLE plan_versions (
      business_id uuid, id uuid, plan_id uuid NOT NULL, sequence integer NOT NULL CHECK(sequence>0),
      previous_id uuid, baseline_id uuid NOT NULL, author text NOT NULL,
      name text NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 160),
      target date NOT NULL CHECK(extract(day FROM target)=1),
      mode text NOT NULL CHECK(mode IN ('full','incremental')),
      engine text NOT NULL, preview_hash text NOT NULL CHECK(length(preview_hash)=64),
      snapshot jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
      created_tx xid8 NOT NULL DEFAULT pg_current_xact_id(),
      PRIMARY KEY(business_id,id), UNIQUE(business_id,plan_id,sequence),
      UNIQUE(business_id,plan_id,id),
      FOREIGN KEY(business_id,plan_id) REFERENCES plans,
      FOREIGN KEY(business_id,plan_id,previous_id) REFERENCES plan_versions(business_id,plan_id,id),
      FOREIGN KEY(business_id,baseline_id) REFERENCES revisions,
      FOREIGN KEY(business_id,author) REFERENCES memberships(business_id,subject)
    );
    CREATE INDEX plan_baselines ON plan_versions(business_id,baseline_id);
    CREATE INDEX recent_versions ON plan_versions(business_id,created_at DESC,id);
    ALTER TABLE plans ADD FOREIGN KEY(business_id,id,current_id)
        REFERENCES plan_versions(business_id,plan_id,id);

    CREATE FUNCTION advance_plan() RETURNS trigger
    LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
    BEGIN
      IF NEW.version<>OLD.version+1 OR NOT EXISTS (
        SELECT 1 FROM plan_versions v WHERE v.business_id=OLD.business_id AND v.plan_id=OLD.id
        AND v.id=NEW.current_id AND v.sequence=NEW.version AND v.created_tx=pg_current_xact_id()
        AND v.previous_id IS NOT DISTINCT FROM OLD.current_id
      ) THEN
        RAISE EXCEPTION 'invalid version' USING ERRCODE='23514';
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER advance_plan BEFORE UPDATE ON plans
      FOR EACH ROW EXECUTE FUNCTION advance_plan();

    CREATE FUNCTION check_version() RETURNS trigger
    LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
    BEGIN
      IF NOT EXISTS (SELECT 1 FROM plans p WHERE p.business_id=NEW.business_id
        AND p.id=NEW.plan_id AND p.version>=NEW.sequence) THEN
        RAISE EXCEPTION 'unpublished version' USING ERRCODE='23514';
      END IF;
      RETURN NULL;
    END $$;
    CREATE CONSTRAINT TRIGGER version_link AFTER INSERT ON plan_versions
      DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_version();

    GRANT SELECT,INSERT(business_id,id),UPDATE(current_id,version) ON plans TO margin_runtime;
    GRANT SELECT,INSERT(business_id,id,plan_id,sequence,previous_id,baseline_id,author,
      name,target,mode,engine,preview_hash,snapshot) ON plan_versions TO margin_runtime;
    """)
    for table in ("plans", "plan_versions"):
        actor = (
            " AND author=current_setting('margin.subject',true)" if table == "plan_versions" else ""
        )
        predicate = f"""business_id=nullif(current_setting('margin.business',true),'')::uuid
            AND EXISTS (SELECT 1 FROM memberships m WHERE m.business_id={table}.business_id
            AND m.subject=current_setting('margin.subject',true) AND m.active)"""
        op.execute(f"""ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
            ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
            CREATE POLICY scoped ON {table} USING ({predicate}) WITH CHECK ({predicate}{actor});""")


def downgrade() -> None:
    raise RuntimeError("Forward-only. Restore an isolated backup to reverse.")
