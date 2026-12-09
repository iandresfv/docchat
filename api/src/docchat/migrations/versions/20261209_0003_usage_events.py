"""usage ledger: usage_events, filled from the answers that exist

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "usage_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.Enum("answer", "ingestion", name="usage_kind"), nullable=False),
        sa.Column("tokens", sa.Integer(), server_default="0", nullable=False),
        sa.Column("pages", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "cost_usd", sa.Numeric(precision=12, scale=6), server_default="0", nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_usage_events_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_usage_events")),
    )
    op.create_index(
        op.f("ix_usage_events_user_id_created_at"), "usage_events", ["user_id", "created_at"]
    )
    op.create_index(op.f("ix_usage_events_kind_created_at"), "usage_events", ["kind", "created_at"])
    # The answers that still exist keep counting towards this month's budgets.
    op.execute(
        """
        INSERT INTO usage_events (id, user_id, kind, tokens, cost_usd, created_at)
        SELECT gen_random_uuid(),
               conversations.user_id,
               'answer',
               COALESCE((messages.usage->>'input_tokens')::integer, 0)
                   + COALESCE((messages.usage->>'output_tokens')::integer, 0),
               COALESCE((messages.usage->>'cost_usd')::numeric, 0),
               messages.created_at
        FROM messages
        JOIN conversations ON conversations.id = messages.conversation_id
        WHERE messages.role = 'assistant' AND jsonb_typeof(messages.usage) = 'object'
        """
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_usage_events_kind_created_at"), table_name="usage_events")
    op.drop_index(op.f("ix_usage_events_user_id_created_at"), table_name="usage_events")
    op.drop_table("usage_events")
    op.execute("DROP TYPE usage_kind")
