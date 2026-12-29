"""Immutable report snapshots with trace-level invalidation."""

from alembic import op

revision = "v6"
down_revision = "v5"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE cohorts(name text PRIMARY KEY, fingerprint text UNIQUE NOT NULL, doc jsonb NOT NULL);
    CREATE TABLE reports(id text PRIMARY KEY, manifest_hash text NOT NULL REFERENCES cohorts(fingerprint),
       evaluator_id text REFERENCES evaluators, label_snapshot text NOT NULL, config jsonb NOT NULL,
       aggregate jsonb NOT NULL, created_at timestamptz DEFAULT now());
    CREATE TABLE report_inputs(report_id text REFERENCES reports ON DELETE CASCADE, trace_id text,revision int,
       PRIMARY KEY(report_id,trace_id),FOREIGN KEY(trace_id,revision) REFERENCES snapshots ON DELETE CASCADE);
    CREATE INDEX invalidation ON report_inputs(trace_id);
    CREATE FUNCTION expire_reports() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN DELETE FROM reports WHERE id IN (SELECT report_id FROM report_inputs WHERE trace_id=OLD.trace_id);
    RETURN OLD; END $$;
    CREATE TRIGGER expire_before_delete BEFORE DELETE ON runs FOR EACH ROW EXECUTE FUNCTION expire_reports();
    CREATE FUNCTION immutable_result() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'immutable snapshot'; END $$;
    CREATE TRIGGER immutable_report BEFORE UPDATE ON reports FOR EACH ROW EXECUTE FUNCTION immutable_result();
    CREATE TRIGGER immutable_cohort BEFORE UPDATE ON cohorts FOR EACH ROW EXECUTE FUNCTION immutable_result();
    """)


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER expire_before_delete ON runs; DROP TABLE report_inputs,reports,cohorts; DROP FUNCTION expire_reports(),immutable_result()"
    )
