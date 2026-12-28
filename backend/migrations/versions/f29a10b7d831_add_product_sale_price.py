"""Add optional product prices without changing historical sales."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f29a10b7d831"
down_revision: str | Sequence[str] | None = "d31f6a8c2b40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Keep old products without a configured price."""

    with op.batch_alter_table("products") as batch:
        batch.add_column(sa.Column("sale_price", sa.Numeric(18, 2), nullable=True))
        batch.create_check_constraint("nonnegative_sale_price", "sale_price >= 0")


def downgrade() -> None:
    """Remove only the new catalog field."""

    with op.batch_alter_table("products") as batch:
        batch.drop_constraint("nonnegative_sale_price", type_="check")
        batch.drop_column("sale_price")
