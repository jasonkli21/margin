"""Outcome history, retention and owner closure. Maintenance has execute-only access."""

from alembic import op

revision = "005"
down_revision = "004"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE outcome_reviews (
      business_id uuid, id uuid DEFAULT gen_random_uuid(), version_id uuid NOT NULL,
      revision_id uuid NOT NULL, author text NOT NULL,
      status text NOT NULL CHECK(status IN ('Implemented','Partly implemented','Not implemented','Unsure')),
      reviewed_at timestamptz NOT NULL DEFAULT clock_timestamp(), snapshot jsonb NOT NULL,
      PRIMARY KEY(business_id,id),
      FOREIGN KEY(business_id,version_id) REFERENCES plan_versions,
      FOREIGN KEY(business_id,revision_id) REFERENCES revisions,
      FOREIGN KEY(business_id,author) REFERENCES memberships(business_id,subject)
    );
    CREATE INDEX review_history ON outcome_reviews(business_id,version_id,reviewed_at DESC);
    GRANT SELECT, INSERT(business_id,version_id,revision_id,author,status,snapshot)
      ON outcome_reviews TO margin_runtime;

    CREATE TABLE pilot_events (
      business_id uuid REFERENCES businesses, event text NOT NULL,
      ref uuid NOT NULL, occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
      PRIMARY KEY(business_id,event,ref),
      CHECK(event IN ('setup_started','preview_ready','published','scenario_saved',
        'outcome_reviewed','export_completed'))
    );
    GRANT SELECT, INSERT(business_id,event,ref) ON pilot_events TO margin_runtime;

    -- No FK to the tenant. This evidence must outlive it.
    CREATE TABLE deletion_jobs (
      business_id uuid PRIMARY KEY, fingerprint text NOT NULL UNIQUE,
      receipt uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(), request_key uuid NOT NULL,
      requested_at timestamptz NOT NULL DEFAULT clock_timestamp(),
      next_try timestamptz NOT NULL DEFAULT clock_timestamp(), claim uuid,
      attempts int NOT NULL DEFAULT 0, finished_at timestamptz
    );
    ALTER TABLE deletion_jobs ENABLE ROW LEVEL SECURITY;
    ALTER TABLE deletion_jobs FORCE ROW LEVEL SECURITY;
    CREATE POLICY internal ON deletion_jobs TO margin_migrate USING(true) WITH CHECK(true);

    ALTER TABLE drafts ADD COLUMN grace_until timestamptz DEFAULT (now()+interval '7 days');
    ALTER TABLE drafts ALTER COLUMN grace_until DROP DEFAULT;
    CREATE INDEX expiry ON write_receipts(expires_at);
    CREATE INDEX abandoned ON drafts(updated_at);
    ALTER TABLE revisions ALTER COLUMN published_at SET DEFAULT clock_timestamp();
    ALTER TABLE plan_versions ALTER COLUMN created_at SET DEFAULT clock_timestamp();
    """)
    for table in ("outcome_reviews", "pilot_events"):
        actor = (
            " AND author=current_setting('margin.subject',true)"
            if table == "outcome_reviews"
            else ""
        )
        scope = f"""business_id=nullif(current_setting('margin.business',true),'')::uuid
            AND EXISTS (SELECT 1 FROM memberships m WHERE m.business_id={table}.business_id
            AND m.subject=current_setting('margin.subject',true) AND m.active)"""
        op.execute(f"""ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
          ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
          CREATE POLICY scoped ON {table} USING ({scope}) WITH CHECK ({scope}{actor});""")

    # Fixed-path definer functions need access after membership is disabled.
    for table in [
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
        "plans",
        "plan_versions",
        "audit_events",
        "write_receipts",
        "outcome_reviews",
        "pilot_events",
    ]:
        op.execute(
            f"CREATE POLICY lifecycle ON {table} TO margin_migrate USING(true) WITH CHECK(true)"
        )
    op.execute("""
    CREATE FUNCTION closed_owner() RETURNS boolean LANGUAGE sql SECURITY DEFINER
    SET search_path=pg_catalog,public,pg_temp AS $$
      SELECT EXISTS(SELECT FROM deletion_jobs WHERE fingerprint=
        encode(sha256(convert_to(current_setting('margin.subject',true),'UTF8')),'hex'))
    $$;
    CREATE FUNCTION prevent_recreation() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,public,pg_temp AS $$
    BEGIN
      IF closed_owner() THEN RAISE EXCEPTION 'inactive'; END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER check_owner BEFORE INSERT ON users FOR EACH ROW EXECUTE FUNCTION prevent_recreation();

    CREATE FUNCTION close_owner(b uuid,k uuid,n text,r uuid) RETURNS uuid
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    DECLARE s text:=nullif(current_setting('margin.subject',true),'');
      f text:=encode(sha256(convert_to(s,'UTF8')),'hex'); result uuid;
    BEGIN
      IF s IS NULL THEN RETURN NULL; END IF;
      PERFORM pg_advisory_xact_lock(hashtextextended(s,1));
      SELECT receipt INTO result FROM deletion_jobs
        WHERE business_id=b AND fingerprint=f AND request_key=k;
      IF FOUND THEN RETURN result; END IF;
      PERFORM FROM businesses t JOIN memberships m USING(business_id)
        WHERE t.business_id=b AND m.subject=s AND m.active AND m.role='owner'
        AND t.name=n FOR UPDATE OF t,m;
      IF NOT FOUND THEN RETURN NULL; END IF;
      INSERT INTO audit_events(business_id,actor,action,object_id,request_id)
        VALUES(b,s,'closure',b,r);
      INSERT INTO deletion_jobs(business_id,fingerprint,request_key) VALUES(b,f,k)
        RETURNING receipt INTO result;
      UPDATE memberships SET active=false WHERE business_id=b AND subject=s;
      RETURN result;
    END $$;

    CREATE FUNCTION expire_keys() RETURNS void LANGUAGE sql SECURITY DEFINER
    SET search_path=pg_catalog,public,pg_temp AS $$
      DELETE FROM write_receipts w WHERE business_id=nullif(current_setting('margin.business',true),'')::uuid
        AND actor=current_setting('margin.subject',true) AND expires_at<=clock_timestamp()
        AND EXISTS(SELECT FROM memberships m WHERE m.business_id=w.business_id AND m.active AND m.subject=w.actor)
    $$;

    CREATE FUNCTION retention(apply_changes boolean) RETURNS TABLE(drafts_due bigint,keys_due bigint,
      events_due bigint,pending bigint,overdue bigint) LANGUAGE plpgsql SECURITY DEFINER
    SET search_path=pg_catalog,public,pg_temp AS $$
    DECLARE b uuid;
    BEGIN
      SELECT count(*) INTO drafts_due FROM drafts WHERE greatest(updated_at+interval '30 days',grace_until)<=now();
      SELECT count(*) INTO keys_due FROM write_receipts WHERE expires_at<=now();
      SELECT count(*) INTO events_due FROM pilot_events WHERE occurred_at<=now()-interval '90 days';
      SELECT count(*),count(*) FILTER(WHERE requested_at<=now()-interval '7 days')
        INTO pending,overdue FROM deletion_jobs WHERE finished_at IS NULL;
      IF apply_changes THEN
        FOR b IN SELECT business_id FROM businesses WHERE business_id IN (
          SELECT business_id FROM drafts WHERE greatest(updated_at+interval '30 days',grace_until)<=now()
          UNION SELECT business_id FROM write_receipts WHERE expires_at<=now()
          UNION SELECT business_id FROM pilot_events WHERE occurred_at<=now()-interval '90 days')
          ORDER BY business_id FOR UPDATE SKIP LOCKED LOOP
          DELETE FROM draft_lines WHERE business_id=b AND parent_id IN
            (SELECT id FROM drafts WHERE business_id=b AND greatest(updated_at+interval '30 days',grace_until)<=now());
          DELETE FROM drafts WHERE business_id=b AND greatest(updated_at+interval '30 days',grace_until)<=now();
          DELETE FROM write_receipts WHERE business_id=b AND expires_at<=now();
          DELETE FROM pilot_events WHERE business_id=b AND occurred_at<=now()-interval '90 days';
        END LOOP;
      END IF;
      RETURN NEXT;
    END $$;

    CREATE FUNCTION claim_deletion() RETURNS TABLE(ticket uuid,uid text)
    LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
      WITH ready AS (
        SELECT j.business_id,m.subject FROM deletion_jobs j JOIN memberships m USING(business_id)
        WHERE NOT m.active AND j.finished_at IS NULL AND j.next_try<=now()
          AND j.fingerprint=encode(sha256(convert_to(m.subject,'UTF8')),'hex')
          AND NOT EXISTS(SELECT FROM memberships a WHERE a.subject=m.subject AND a.active)
        ORDER BY j.requested_at LIMIT 1 FOR UPDATE OF j SKIP LOCKED)
      UPDATE deletion_jobs j SET attempts=attempts+1,claim=gen_random_uuid(),
        next_try=now()+make_interval(mins=>least(360,5*(1<<least(attempts,7))))
        FROM ready WHERE j.business_id=ready.business_id RETURNING j.claim,ready.subject
    $$;

    CREATE FUNCTION finish_deletion(ticket uuid) RETURNS boolean
    LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
    DECLARE b uuid; s text;
    BEGIN
      SELECT j.business_id,m.subject INTO b,s FROM deletion_jobs j JOIN memberships m USING(business_id)
        WHERE j.claim=ticket AND j.finished_at IS NULL AND NOT m.active AND j.next_try>now()
        AND j.fingerprint=encode(sha256(convert_to(m.subject,'UTF8')),'hex') FOR UPDATE OF j,m;
      IF NOT FOUND OR EXISTS(SELECT FROM memberships WHERE subject=s AND active) THEN RETURN false; END IF;
      PERFORM FROM businesses WHERE business_id=b FOR UPDATE;
      DELETE FROM outcome_reviews WHERE business_id=b;
      DELETE FROM pilot_events WHERE business_id=b;
      DELETE FROM audit_events WHERE business_id=b;
      DELETE FROM write_receipts WHERE business_id=b;
      DELETE FROM draft_lines WHERE business_id=b;
      DELETE FROM drafts WHERE business_id=b;
      WITH removed AS (DELETE FROM plan_versions WHERE business_id=b)
        DELETE FROM plans WHERE business_id=b;
      DELETE FROM statement_lines WHERE business_id=b;
      WITH removed AS (DELETE FROM revisions WHERE business_id=b)
        DELETE FROM periods WHERE business_id=b;
      DELETE FROM recurring_rules WHERE business_id=b;
      DELETE FROM mapping_versions WHERE business_id=b;
      DELETE FROM accounts WHERE business_id=b;
      DELETE FROM locations WHERE business_id=b;
      DELETE FROM memberships WHERE business_id=b AND subject=s;
      DELETE FROM users WHERE subject=s;
      DELETE FROM businesses WHERE business_id=b;
      UPDATE deletion_jobs SET finished_at=clock_timestamp(),claim=NULL WHERE business_id=b;
      RETURN true;
    END $$;
    REVOKE ALL ON FUNCTION closed_owner(),prevent_recreation(),close_owner(uuid,uuid,text,uuid),
      expire_keys(),retention(boolean),claim_deletion(),finish_deletion(uuid) FROM PUBLIC;
    GRANT EXECUTE ON FUNCTION closed_owner(),close_owner(uuid,uuid,text,uuid),expire_keys() TO margin_runtime;
    DO $$ BEGIN IF EXISTS(SELECT FROM pg_roles WHERE rolname='margin_maintenance') THEN
      GRANT EXECUTE ON FUNCTION retention(boolean),claim_deletion(),finish_deletion(uuid) TO margin_maintenance;
    END IF; END $$;
    """)
