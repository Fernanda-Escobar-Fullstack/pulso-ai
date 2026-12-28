"""Archive ingredients and products without losing financial history."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e91b6a4c2d07"
down_revision: str | Sequence[str] | None = "c83e2f4b9a61"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add archive flags to catalog records."""

    with op.batch_alter_table("ingredients") as batch_op:
        batch_op.add_column(
            sa.Column(
                "is_active", sa.Boolean(), server_default=sa.true(), nullable=False
            )
        )
    with op.batch_alter_table("products") as batch_op:
        batch_op.add_column(
            sa.Column(
                "is_active", sa.Boolean(), server_default=sa.true(), nullable=False
            )
        )


def downgrade() -> None:
    """Remove catalog archive flags."""

    with op.batch_alter_table("products") as batch_op:
        batch_op.drop_column("is_active")
    with op.batch_alter_table("ingredients") as batch_op:
        batch_op.drop_column("is_active")
