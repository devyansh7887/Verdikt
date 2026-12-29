"""Preserve post-closure judgments independently from the original review export."""

from alembic import op

revision = "v7"
down_revision = "v6"


def upgrade() -> None:
    op.execute("""
    ALTER TABLE judge_attempts ADD COLUMN billing jsonb;
    CREATE TABLE post_reviews (
        round integer NOT NULL REFERENCES review_rounds,
        trace_id text NOT NULL,
        revision integer NOT NULL,
        kind text NOT NULL CHECK (kind IN ('resolve','support')),
        item text NOT NULL,
        packet_hash text NOT NULL,
        assessor_hash text NOT NULL,
        decision jsonb NOT NULL,
        note text NOT NULL,
        recorded_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (round,trace_id,revision,kind,item),
        FOREIGN KEY(trace_id,revision) REFERENCES snapshots ON DELETE CASCADE,
        CHECK ((kind='resolve') = (item='resolution'))
    );
    CREATE TRIGGER immutable_post_review BEFORE UPDATE ON post_reviews
        FOR EACH ROW EXECUTE FUNCTION immutable_result();
    """)


def downgrade() -> None:
    op.execute(
        "DROP TABLE post_reviews; ALTER TABLE judge_attempts DROP COLUMN billing"
    )
