"""Separate investigated prices from daily purchases."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7c4e2a19f08"
down_revision: str | Sequence[str] | None = "e91b6a4c2d07"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Mark existing price records as references and support daily purchases."""

    with op.batch_alter_table("purchases") as batch_op:
        batch_op.add_column(
            sa.Column(
                "record_type",
                sa.String(length=16),
                server_default="reference",
                nullable=False,
            )
        )
        batch_op.create_check_constraint(
            "supported_purchase_record_type",
            "record_type IN ('reference', 'daily')",
        )


def downgrade() -> None:
    """Return to the previous shared purchase representation."""

    with op.batch_alter_table("purchases") as batch_op:
        batch_op.drop_constraint("supported_purchase_record_type", type_="check")
        batch_op.drop_column("record_type")
