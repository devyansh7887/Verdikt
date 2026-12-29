from alembic import op

revision = "v2"
down_revision = "v1"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE evaluators(id text PRIMARY KEY, config jsonb NOT NULL);
    CREATE TABLE jobs(id bigserial PRIMARY KEY,trace_id text,revision int,evaluator_id text REFERENCES evaluators,
      state text NOT NULL DEFAULT 'pending',attempts int NOT NULL DEFAULT 0,lease_until timestamptz,
      lease_token text,next_attempt timestamptz NOT NULL,error text,
      UNIQUE(trace_id,revision,evaluator_id), FOREIGN KEY(trace_id,revision) REFERENCES snapshots ON DELETE CASCADE);
    CREATE INDEX queue ON jobs(state,next_attempt);
    CREATE TABLE run_results(trace_id text,revision int,evaluator_id text,candidate_id text,
      attribution_state text,result jsonb NOT NULL, latency_ms double precision,
      PRIMARY KEY(trace_id,revision,evaluator_id),
      FOREIGN KEY(trace_id,candidate_id) REFERENCES spans ON DELETE CASCADE,
      FOREIGN KEY(trace_id,revision,evaluator_id) REFERENCES jobs(trace_id,revision,evaluator_id) ON DELETE CASCADE);
    CREATE TABLE verdicts(trace_id text,revision int,evaluator_id text,span_id text,source text,
      status text,category text,evidence jsonb,reason text,
      PRIMARY KEY(trace_id,revision,evaluator_id,span_id,source),
      FOREIGN KEY(trace_id,span_id) REFERENCES spans ON DELETE CASCADE,
      FOREIGN KEY(trace_id,revision,evaluator_id) REFERENCES run_results ON DELETE CASCADE)
    """)


def downgrade() -> None:
    op.execute("DROP TABLE verdicts,run_results,jobs,evaluators")
