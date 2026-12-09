"""usage ledger: the PDF an ingestion charged for, so a failure can give its pages back

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Earlier rows stay without a PDF: their uploads are settled.
    op.add_column("usage_events", sa.Column("pdf_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_usage_events_pdf_id_pdfs"),
        "usage_events",
        "pdfs",
        ["pdf_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_usage_events_pdf_id"), "usage_events", ["pdf_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_usage_events_pdf_id"), table_name="usage_events")
    op.drop_constraint(op.f("fk_usage_events_pdf_id_pdfs"), "usage_events", type_="foreignkey")
    op.drop_column("usage_events", "pdf_id")
