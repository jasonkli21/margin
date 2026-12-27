"""Immutable owner work. Membership deletion purges every copy in the same transaction."""

from alembic import op

revision = "006"
down_revision = "005"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE workspace_versions (
      business_id uuid, id uuid, author text NOT NULL,
      kind text NOT NULL CHECK(kind IN ('forecast','budget','cash','recipe','ingredient','invoice','mix','tracking','dismiss')),
      source_key text NOT NULL, title text NOT NULL,
      sequence integer NOT NULL CHECK(sequence>0), previous_id uuid,
      parent_sequence integer GENERATED ALWAYS AS (sequence-1) STORED,
      CHECK ((sequence=1)=(previous_id IS NULL)),
      ordinal bigint GENERATED ALWAYS AS IDENTITY,
      created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
      fingerprint text NOT NULL, preview_hash text NOT NULL, zone text NOT NULL,
      inputs jsonb NOT NULL, result jsonb NOT NULL,
      PRIMARY KEY(business_id,id),
      UNIQUE(business_id,kind,source_key,sequence),
      UNIQUE(business_id,kind,source_key,id,sequence),
      FOREIGN KEY(business_id,kind,source_key,previous_id,parent_sequence)
        REFERENCES workspace_versions(business_id,kind,source_key,id,sequence),
      FOREIGN KEY(business_id,author) REFERENCES memberships(business_id,subject) ON DELETE CASCADE
    );
    CREATE UNIQUE INDEX workspace_successor ON workspace_versions(business_id,previous_id)
      WHERE previous_id IS NOT NULL;
    CREATE INDEX workspace_order ON workspace_versions(business_id,ordinal DESC);
    ALTER TABLE workspace_versions ENABLE ROW LEVEL SECURITY;
    ALTER TABLE workspace_versions FORCE ROW LEVEL SECURITY;
    CREATE POLICY lifecycle ON workspace_versions TO margin_migrate USING(true) WITH CHECK(true);
    CREATE POLICY scoped ON workspace_versions TO margin_runtime USING (
      business_id=nullif(current_setting('margin.business',true),'')::uuid
      AND EXISTS (SELECT FROM memberships m WHERE m.business_id=workspace_versions.business_id
        AND m.active AND m.subject=current_setting('margin.subject',true))
    ) WITH CHECK (
      business_id=nullif(current_setting('margin.business',true),'')::uuid
      AND author=current_setting('margin.subject',true)
      AND EXISTS (SELECT FROM memberships m WHERE m.business_id=workspace_versions.business_id
        AND m.active AND m.subject=current_setting('margin.subject',true))
    );
    GRANT SELECT,INSERT(business_id,id,author,kind,source_key,title,sequence,previous_id,
      fingerprint,preview_hash,zone,inputs,result) ON workspace_versions TO margin_runtime;
    """)
