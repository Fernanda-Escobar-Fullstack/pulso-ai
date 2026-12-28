"""Preserve ingredient labels, units, and recipe line costs before catalog edits."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c72e4a816f30"
down_revision: str | Sequence[str] | None = "a19b7e540c32"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "purchase_lines",
        sa.Column("ingredient_name_snapshot", sa.String(160), nullable=True),
    )
    op.add_column(
        "purchase_lines", sa.Column("base_unit_snapshot", sa.String(16), nullable=True)
    )
    op.add_column(
        "recipe_items",
        sa.Column("ingredient_name_snapshot", sa.String(160), nullable=True),
    )
    op.add_column(
        "recipe_items", sa.Column("cost_snapshot", sa.Numeric(24, 9), nullable=True)
    )
    for table in ("purchase_lines", "recipe_items"):
        op.execute(
            sa.text(
                f"UPDATE {table} SET ingredient_name_snapshot = (SELECT name FROM ingredients WHERE ingredients.id = {table}.ingredient_id AND ingredients.business_id = {table}.business_id)"
            )
        )
    op.execute(
        sa.text(
            "UPDATE purchase_lines SET base_unit_snapshot = (SELECT base_unit FROM ingredients WHERE ingredients.id = purchase_lines.ingredient_id AND ingredients.business_id = purchase_lines.business_id)"
        )
    )
    # Freeze only prices already recorded when the recipe was created; missing evidence stays NULL.
    op.execute(
        sa.text(
            """
        UPDATE recipe_items SET cost_snapshot = (
          SELECT 1.0 * pl.total_price * recipe_items.quantity
             * CASE recipe_items.unit WHEN 'kg' THEN 1000 WHEN 'l' THEN 1000 ELSE 1 END
             / (pl.quantity * CASE pl.unit WHEN 'kg' THEN 1000 WHEN 'l' THEN 1000 ELSE 1 END)
          FROM purchase_lines pl JOIN purchases p ON p.id = pl.purchase_id
          JOIN recipe_versions rv ON rv.id = recipe_items.recipe_version_id
          WHERE pl.business_id = recipe_items.business_id AND p.business_id = recipe_items.business_id
            AND pl.ingredient_id = recipe_items.ingredient_id
            AND p.created_at <= rv.created_at AND p.purchased_at <= rv.created_at
          ORDER BY p.purchased_at DESC, p.created_at DESC, p.id DESC LIMIT 1
        )
    """,
        ),
    )


def downgrade() -> None:
    for column in ("ingredient_name_snapshot", "cost_snapshot"):
        op.drop_column("recipe_items", column)
    for column in ("ingredient_name_snapshot", "base_unit_snapshot"):
        op.drop_column("purchase_lines", column)
