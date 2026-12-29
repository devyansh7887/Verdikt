"""Local independent check receipts."""

from alembic import op

revision = "v5"
down_revision = "v4"


def upgrade() -> None:
    op.execute("""CREATE TABLE receipts(trace_id text,revision int,payload jsonb NOT NULL,signature text NOT NULL,
    recorded_at timestamptz DEFAULT now(),PRIMARY KEY(trace_id,revision),
    FOREIGN KEY(trace_id,revision) REFERENCES snapshots ON DELETE CASCADE)""")


def downgrade() -> None:
    op.execute("DROP TABLE receipts")
