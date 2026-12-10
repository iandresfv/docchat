"""pdfs: why an ingestion failed as a code and its numbers, filled from the stored messages

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The messages the API has stored under a failed PDF, by code. Anything else (a provider's
# message, from before those were kept out) stays without a code: the client words it in
# general terms.
KNOWN = {
    "ingestion-failed": "This PDF could not be indexed because of a problem on our side%",
    "pdf-unreadable": "The file is not a readable PDF.",
    "pdf-without-text": "The PDF has no text layer; scanned documents are not supported.",
    "pdf-encrypted": "The PDF is password-protected.",
}
TOO_MANY_PAGES = r"^The PDF has (\d+) pages; the limit is (\d+)\.$"


def upgrade() -> None:
    op.add_column("pdfs", sa.Column("error_code", sa.String(), nullable=True))
    op.add_column(
        "pdfs", sa.Column("error_params", postgresql.JSONB(astext_type=sa.Text()), nullable=True)
    )
    for code, pattern in KNOWN.items():
        op.execute(
            sa.text("UPDATE pdfs SET error_code = :code WHERE error LIKE :pattern").bindparams(
                code=code, pattern=pattern
            )
        )
    op.execute(
        sa.text(
            """
            UPDATE pdfs
            SET error_code = 'too-many-pages',
                error_params = jsonb_build_object(
                    'pages', (regexp_match(error, :pattern))[1]::integer,
                    'limit', (regexp_match(error, :pattern))[2]::integer
                )
            WHERE error ~ :pattern
            """
        ).bindparams(pattern=TOO_MANY_PAGES)
    )


def downgrade() -> None:
    op.drop_column("pdfs", "error_params")
    op.drop_column("pdfs", "error_code")
