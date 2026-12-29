"""Judge identity, shared quota reservations and snapshot-scoped response reuse."""

from alembic import op

revision = "v4"
down_revision = "v3"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE judge_runtime(
      singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
      evaluator_id text REFERENCES evaluators, reason text NOT NULL,
      seen_at timestamptz NOT NULL DEFAULT now());
    CREATE TABLE judge_days(
      day date PRIMARY KEY, charged bigint NOT NULL CHECK(charged>=0));
    CREATE TABLE judge_attempts(
      id bigserial PRIMARY KEY, evaluator_id text NOT NULL REFERENCES evaluators,
      trace_id text REFERENCES runs ON DELETE CASCADE,
      revision integer, job_id bigint REFERENCES jobs ON DELETE SET NULL,
      span_id text, kind text NOT NULL, input_hash text NOT NULL, state text NOT NULL,
      day date REFERENCES judge_days, reserved bigint NOT NULL, used_tokens bigint,
      latency_ms double precision, started_at timestamptz NOT NULL DEFAULT now());
    CREATE INDEX calls_per_run ON judge_attempts(trace_id);
    CREATE TABLE judge_cache(
      trace_id text, revision integer, evaluator_id text, input_hash text,
      response jsonb NOT NULL, PRIMARY KEY(trace_id, revision, evaluator_id,input_hash),
      FOREIGN KEY(trace_id,revision,evaluator_id) REFERENCES jobs(trace_id,revision,evaluator_id) ON DELETE CASCADE);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE judge_cache,judge_attempts,judge_days,judge_runtime")
