"""Add business preferences and financial record states."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c83e2f4b9a61"
down_revision: str | Sequence[str] | None = "a72d6c814f20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add fields required by manual business management."""

    op.drop_table("production_sheets")

    with op.batch_alter_table("businesses") as batch_op:
        batch_op.add_column(
            sa.Column(
                "business_type",
                sa.String(length=80),
                server_default="food_business",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column("preferences", sa.JSON(), server_default="{}", nullable=False)
        )

    with op.batch_alter_table("expenses") as batch_op:
        batch_op.add_column(
            sa.Column(
                "cost_type",
                sa.String(length=16),
                server_default="fixed",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "periodicity",
                sa.String(length=20),
                server_default="monthly",
                nullable=False,
            )
        )
        batch_op.create_check_constraint(
            "supported_cost_type",
            "cost_type IN ('fixed', 'variable')",
        )
        batch_op.create_check_constraint(
            "supported_periodicity",
            "periodicity IN ('one_time', 'weekly', 'monthly', 'yearly')",
        )

    with op.batch_alter_table("sales") as batch_op:
        batch_op.add_column(
            sa.Column(
                "status", sa.String(length=16), server_default="active", nullable=False
            )
        )
        batch_op.add_column(
            sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.create_check_constraint(
            "supported_status",
            "status IN ('active', 'cancelled')",
        )


def downgrade() -> None:
    """Remove the fields added for business management."""

    with op.batch_alter_table("sales") as batch_op:
        batch_op.drop_constraint(op.f("ck_sales_supported_status"), type_="check")
        batch_op.drop_column("cancelled_at")
        batch_op.drop_column("status")

    with op.batch_alter_table("expenses") as batch_op:
        batch_op.drop_constraint(
            op.f("ck_expenses_supported_periodicity"), type_="check"
        )
        batch_op.drop_constraint(op.f("ck_expenses_supported_cost_type"), type_="check")
        batch_op.drop_column("periodicity")
        batch_op.drop_column("cost_type")

    with op.batch_alter_table("businesses") as batch_op:
        batch_op.drop_column("preferences")
        batch_op.drop_column("business_type")

    op.create_table(
        "production_sheets",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("recipe_version_id", sa.Uuid(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_production_sheets_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "file_id"],
            ["media_assets.business_id", "media_assets.id"],
            name="fk_sheet_file_same_business",
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "product_id"],
            ["products.business_id", "products.id"],
            name="fk_sheet_product_same_business",
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "recipe_version_id"],
            ["recipe_versions.business_id", "recipe_versions.id"],
            name="fk_sheet_recipe_same_business",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_production_sheets")),
        sa.UniqueConstraint(
            "business_id", "id", name=op.f("uq_production_sheets_business_id_id")
        ),
    )
    op.create_index(
        "ix_production_sheets_business_id",
        "production_sheets",
        ["business_id"],
        unique=False,
    )
