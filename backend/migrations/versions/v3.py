"""Scoped reviewers, frozen manifests and final labels."""

from alembic import op

revision = "v3"
down_revision = "v2"


def upgrade() -> None:
    op.execute("""
    CREATE TABLE review_rounds (
        round integer PRIMARY KEY, rubric_version text NOT NULL, manifest_hash text UNIQUE NOT NULL,
        manifest jsonb NOT NULL, frozen_at timestamptz NOT NULL DEFAULT now(), closed_at timestamptz,
        export jsonb, export_hash text
    );
    CREATE TABLE split_groups (family text PRIMARY KEY, split text NOT NULL);
    CREATE TABLE reviewers (
        reviewer_id text PRIMARY KEY, round integer NOT NULL REFERENCES review_rounds,
        token_hash text NOT NULL UNIQUE, UNIQUE(reviewer_id,round)
    );
    CREATE TABLE review_sessions (
        id text PRIMARY KEY, reviewer_id text NOT NULL REFERENCES reviewers, expires timestamptz NOT NULL
    );
    CREATE TABLE reviews (
        id text PRIMARY KEY, round integer NOT NULL, reviewer_id text NOT NULL,
        rubric_version text NOT NULL, trace_id text NOT NULL, revision integer NOT NULL,
        training boolean NOT NULL, position integer NOT NULL,
        state text NOT NULL DEFAULT 'open' CHECK (state IN ('open','draft','revealed','submitted','skipped')),
        candidate_id text, attribution_state text, note text NOT NULL DEFAULT '',
        started_at timestamptz, submitted_at timestamptz, closed_at timestamptz,
        UNIQUE(trace_id, revision, reviewer_id, rubric_version, round), UNIQUE(id,trace_id),
        FOREIGN KEY(reviewer_id,round) REFERENCES reviewers(reviewer_id,round),
        FOREIGN KEY(trace_id, revision) REFERENCES snapshots ON DELETE CASCADE,
        FOREIGN KEY(trace_id, candidate_id) REFERENCES spans(trace_id,span_id) ON DELETE CASCADE
    );
    CREATE INDEX review_queue ON reviews(reviewer_id,position) WHERE submitted_at IS NULL;
    CREATE INDEX review_scope ON reviews(trace_id) WHERE closed_at IS NULL;
    CREATE TABLE step_labels (
        review_id text, trace_id text NOT NULL, span_id text, status text NOT NULL, category text,
        reason text NOT NULL, evidence jsonb NOT NULL, recovery boolean NOT NULL,
        relevance text NOT NULL, environment boolean NOT NULL,
        PRIMARY KEY(review_id,span_id),
        FOREIGN KEY(review_id,trace_id) REFERENCES reviews(id,trace_id) ON DELETE CASCADE,
        FOREIGN KEY(trace_id,span_id) REFERENCES spans(trace_id,span_id) ON DELETE CASCADE
    );
    CREATE TABLE disagreements(
        round integer REFERENCES review_rounds, trace_id text, revision integer,
        fields jsonb NOT NULL, PRIMARY KEY(round,trace_id,revision),
        FOREIGN KEY(trace_id, revision) REFERENCES snapshots ON DELETE CASCADE
    );
    CREATE FUNCTION freeze_final() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_TABLE_NAME='review_rounds' THEN
        IF OLD.closed_at IS NOT NULL OR OLD.manifest IS DISTINCT FROM NEW.manifest
           OR OLD.manifest_hash <> NEW.manifest_hash OR OLD.rubric_version <> NEW.rubric_version THEN
          RAISE EXCEPTION 'immutable manifest';
        END IF;
      ELSIF TG_TABLE_NAME='reviews' THEN
        IF OLD.submitted_at IS NOT NULL AND (to_jsonb(OLD)-'closed_at') IS DISTINCT FROM (to_jsonb(NEW)-'closed_at') THEN
          RAISE EXCEPTION 'immutable submission';
        END IF;
      ELSIF EXISTS (SELECT FROM reviews WHERE id=NEW.review_id AND submitted_at IS NOT NULL) THEN
        RAISE EXCEPTION 'immutable labels';
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER frozen_round BEFORE UPDATE ON review_rounds FOR EACH ROW EXECUTE FUNCTION freeze_final();
    CREATE TRIGGER frozen_review BEFORE UPDATE ON reviews FOR EACH ROW EXECUTE FUNCTION freeze_final();
    CREATE TRIGGER frozen_label BEFORE UPDATE OR INSERT ON step_labels FOR EACH ROW EXECUTE FUNCTION freeze_final();
    """)


def downgrade() -> None:
    op.execute(
        "DROP TABLE disagreements,step_labels,reviews,review_sessions,reviewers,split_groups,review_rounds; DROP FUNCTION freeze_final()"
    )
