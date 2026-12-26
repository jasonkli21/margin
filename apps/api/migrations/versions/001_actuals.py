"""Single-owner actuals, immutable revisions and scoped access."""

from alembic import op

revision = "001"
down_revision = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE users (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      subject text NOT NULL UNIQUE CHECK(length(subject) BETWEEN 1 AND 128)
    );
    CREATE TABLE businesses (
      business_id uuid PRIMARY KEY, name text NOT NULL, zone text NOT NULL,
      basis text NOT NULL CHECK (basis IN ('cash','accrual','unknown')),
      currency text NOT NULL DEFAULT 'USD' CHECK(currency='USD'),
      version integer NOT NULL DEFAULT 1, rules_version integer NOT NULL DEFAULT 1
    );
    CREATE TABLE memberships (
      business_id uuid PRIMARY KEY REFERENCES businesses,
      id uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(),
      subject text NOT NULL UNIQUE REFERENCES users(subject),
      active boolean NOT NULL DEFAULT true, role text NOT NULL DEFAULT 'owner' CHECK(role='owner'),
      UNIQUE(business_id,subject)
    );
    CREATE TABLE locations (
      business_id uuid PRIMARY KEY REFERENCES businesses, id uuid NOT NULL DEFAULT gen_random_uuid(),
      name text NOT NULL, zone text NOT NULL, UNIQUE(business_id,id)
    );
    CREATE TABLE accounts (
      business_id uuid REFERENCES businesses, id uuid DEFAULT gen_random_uuid(),
      account_key text NOT NULL, PRIMARY KEY(business_id,id), UNIQUE(business_id,account_key)
    );
    CREATE TABLE mapping_versions (
      business_id uuid, id uuid DEFAULT gen_random_uuid(), account_id uuid NOT NULL,
      version integer NOT NULL, label text NOT NULL, category text NOT NULL, convention text NOT NULL,
      PRIMARY KEY(business_id,id), UNIQUE(business_id,account_id,version),
      FOREIGN KEY(business_id,account_id) REFERENCES accounts
    );
    CREATE TABLE recurring_rules (
      business_id uuid REFERENCES businesses, id uuid, version integer NOT NULL, label text NOT NULL,
      account_key text NOT NULL, category text NOT NULL, cents bigint NOT NULL,
      starts date NOT NULL, ends date CHECK(ends>=starts), PRIMARY KEY(business_id,id,version)
    );
    CREATE TABLE periods (
      business_id uuid, id uuid DEFAULT gen_random_uuid(), location_id uuid NOT NULL,
      month date NOT NULL CHECK(extract(day FROM month)=1), current_revision_id uuid,
      lock_version integer NOT NULL DEFAULT 0, PRIMARY KEY(business_id,id),
      UNIQUE(business_id,location_id,month), FOREIGN KEY(business_id,location_id) REFERENCES locations(business_id,id)
    );
    CREATE TABLE revisions (
      business_id uuid, id uuid DEFAULT gen_random_uuid(), period_id uuid NOT NULL, sequence integer NOT NULL,
      author text NOT NULL, published_at timestamptz NOT NULL DEFAULT now(), replaces_id uuid,
      engine_version text NOT NULL, source_hash text, inputs jsonb NOT NULL, totals jsonb NOT NULL,
      PRIMARY KEY(business_id,id), UNIQUE(business_id,period_id,id), UNIQUE(business_id,period_id,sequence),
      FOREIGN KEY(business_id,author) REFERENCES memberships(business_id,subject),
      FOREIGN KEY(business_id,period_id) REFERENCES periods,
      FOREIGN KEY(business_id,period_id,replaces_id) REFERENCES revisions(business_id,period_id,id)
    );
    ALTER TABLE periods ADD FOREIGN KEY(business_id,id,current_revision_id) REFERENCES revisions(business_id,period_id,id);
    CREATE TABLE drafts (
      business_id uuid, id uuid DEFAULT gen_random_uuid(), period_id uuid NOT NULL,
      version integer NOT NULL DEFAULT 1, base_revision_id uuid, source_hash text, inputs jsonb NOT NULL,
      updated_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY(business_id,id), UNIQUE(business_id,period_id),
      FOREIGN KEY(business_id,period_id) REFERENCES periods,
      FOREIGN KEY(business_id,period_id,base_revision_id) REFERENCES revisions(business_id,period_id,id)
    );
    CREATE TABLE audit_events (
      business_id uuid, id uuid DEFAULT gen_random_uuid(), actor text NOT NULL, action text NOT NULL,
      object_id uuid NOT NULL, previous_id uuid, request_id uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY(business_id,id), FOREIGN KEY(business_id,actor) REFERENCES memberships(business_id,subject)
    );
    CREATE TABLE write_receipts (
      business_id uuid, id uuid DEFAULT gen_random_uuid(), actor text NOT NULL, operation text NOT NULL,
      key uuid NOT NULL, request_hash text NOT NULL, result_id uuid NOT NULL, response jsonb NOT NULL,
      expires_at timestamptz NOT NULL DEFAULT now()+interval '24 hours',
      PRIMARY KEY(business_id,id), UNIQUE(business_id,actor,operation,key),
      FOREIGN KEY(business_id,actor) REFERENCES memberships(business_id,subject)
    );
    """)
    for table, parent in [("draft_lines", "drafts"), ("statement_lines", "revisions")]:
        op.execute(f"""CREATE TABLE {table} (
          business_id uuid, id uuid DEFAULT gen_random_uuid(), parent_id uuid NOT NULL, position integer NOT NULL,
          source_cents bigint, cents bigint, mapping_id uuid, rule_id uuid, rule_version integer,
          details jsonb NOT NULL, PRIMARY KEY(business_id,id), UNIQUE(business_id,parent_id,position),
          UNIQUE(business_id,parent_id,rule_id),
          FOREIGN KEY(business_id,parent_id) REFERENCES {parent},
          FOREIGN KEY(business_id,mapping_id) REFERENCES mapping_versions,
          FOREIGN KEY(business_id,rule_id,rule_version) REFERENCES recurring_rules
        )""")
    for table in (
        "users",
        "memberships",
        "businesses",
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
    ):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        if table in ("users", "memberships"):
            predicate = "subject=current_setting('margin.subject',true)"
        else:
            predicate = f"""business_id=nullif(current_setting('margin.business',true),'')::uuid
            AND EXISTS (SELECT 1 FROM memberships m WHERE m.business_id={table}.business_id
            AND m.subject=current_setting('margin.subject',true) AND m.active)"""
        op.execute(f"CREATE POLICY scoped ON {table} USING ({predicate}) WITH CHECK ({predicate})")
        if table in ("users", "memberships", "businesses", "locations"):
            op.execute(
                f"CREATE POLICY setup ON {table} FOR INSERT TO margin_migrate WITH CHECK (true)"
            )
        privileges = "SELECT"
        if table not in ("users", "memberships", "businesses", "locations"):
            privileges += ",INSERT"
        if table in ("drafts", "periods"):
            privileges += ",UPDATE"
        if table in ("drafts", "draft_lines"):
            privileges += ",DELETE"
        op.execute(f"GRANT {privileges} ON {table} TO margin_runtime")
    op.execute("""
    GRANT UPDATE (name,zone,basis,version,rules_version) ON businesses TO margin_runtime;
    GRANT UPDATE (name,zone) ON locations TO margin_runtime;
    CREATE FUNCTION create_business(n text,z text,b text) RETURNS uuid
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
    DECLARE s text := nullif(current_setting('margin.subject',true),'');
            result uuid;
    BEGIN
      IF s IS NULL THEN RAISE EXCEPTION 'missing scope'; END IF;
      PERFORM pg_advisory_xact_lock(hashtextextended(s,1));
      SELECT business_id INTO result FROM memberships WHERE subject=s AND active;
      IF result IS NOT NULL THEN RETURN result; END IF;
      result := gen_random_uuid();
      INSERT INTO users(subject) VALUES(s);
      INSERT INTO businesses(business_id,name,zone,basis) VALUES(result,n,z,b);
      INSERT INTO memberships(business_id,subject) VALUES(result,s);
      INSERT INTO locations(business_id,name,zone) VALUES(result,n,z);
      RETURN result;
    END $$;
    REVOKE ALL ON FUNCTION create_business(text,text,text) FROM PUBLIC;
    GRANT EXECUTE ON FUNCTION create_business(text,text,text) TO margin_runtime;
    """)


def downgrade() -> None:
    raise RuntimeError("Forward-only migration. Restore an isolated backup to reverse.")
