from alembic import op

revision = "v1"
down_revision = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE runs(
      trace_id text PRIMARY KEY,revision int NOT NULL DEFAULT 0,service text,agent_version text,
      started bigint,ended bigint,last_received timestamptz DEFAULT now(),meta jsonb);
    CREATE INDEX explorer ON runs(service,agent_version,started);
    CREATE TABLE snapshots(trace_id text REFERENCES runs ON DELETE CASCADE,revision int,
      meta jsonb NOT NULL,PRIMARY KEY(trace_id,revision));
    CREATE TABLE spans(trace_id text,span_id text,parent_id text,start_ns bigint,end_ns bigint,
      added_revision int NOT NULL,content_hash text NOT NULL,data jsonb NOT NULL,
      PRIMARY KEY(trace_id,span_id),FOREIGN KEY(trace_id,added_revision) REFERENCES snapshots ON DELETE CASCADE);
    CREATE INDEX timeline ON spans(trace_id,start_ns);
    CREATE TABLE outcomes(trace_id text,revision int,check_id text,source text,status text,
      evidence_ref jsonb,recorded_at timestamptz DEFAULT now(),PRIMARY KEY(trace_id,revision),
      FOREIGN KEY(trace_id,revision) REFERENCES snapshots ON DELETE CASCADE);
    CREATE TABLE runtime_events(trace_id text,span_id text,data jsonb NOT NULL,PRIMARY KEY(trace_id,span_id));
    """)


def downgrade() -> None:
    op.execute("DROP TABLE runtime_events,outcomes,spans,snapshots,runs")
