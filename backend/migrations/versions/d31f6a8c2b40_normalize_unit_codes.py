"""Normalize legacy Spanish unit codes."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d31f6a8c2b40"
down_revision: str | Sequence[str] | None = "b7c4e2a19f08"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Store every unit item with the canonical unit code."""

    for table, column in (
        ("ingredients", "base_unit"),
        ("purchase_lines", "unit"),
        ("recipe_items", "unit"),
    ):
        op.execute(
            sa.text(
                f"UPDATE {table} SET {column} = 'unit' "
                f"WHERE lower({column}) IN ('unidad', 'unidades')"
            )
        )


def downgrade() -> None:
    """Keep canonical unit codes because their original alias is unknown."""
