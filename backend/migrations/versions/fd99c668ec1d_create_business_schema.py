"""Create the business tables and their access constraints."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "fd99c668ec1d"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the database tables in dependency order."""
    # Create parent records before their child records.
    op.create_table(
        "businesses",
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "length(currency) = 3",
            name=op.f("ck_businesses_currency_length"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_businesses")),
    )
    op.create_table(
        "users",
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_table(
        "assistant_settings",
        sa.Column("business_id", sa.Uuid(), nullable=True),
        sa.Column("admin_scope", sa.String(length=50), nullable=True),
        sa.Column("prompt_version", sa.String(length=60), nullable=False),
        sa.Column("model_id", sa.String(length=120), nullable=False),
        sa.Column("params", sa.JSON(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_assistant_settings_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_assistant_settings")),
    )
    op.create_index(
        "ix_assistant_settings_business_id",
        "assistant_settings",
        ["business_id"],
        unique=False,
    )
    op.create_table(
        "audit_events",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_audit_events_actor_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_audit_events_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_events")),
    )
    op.create_index(
        "ix_audit_events_business_date",
        "audit_events",
        ["business_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "chat_threads",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("tab", sa.String(length=50), nullable=False),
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
            name=op.f("fk_chat_threads_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_threads")),
        sa.UniqueConstraint(
            "business_id",
            "id",
            name=op.f("uq_chat_threads_business_id_id"),
        ),
    )
    op.create_index(
        "ix_chat_threads_business_id",
        "chat_threads",
        ["business_id"],
        unique=False,
    )
    op.create_table(
        "expenses",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint("amount >= 0", name=op.f("ck_expenses_nonnegative_amount")),
        sa.CheckConstraint(
            "period_end >= period_start",
            name=op.f("ck_expenses_valid_period"),
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_expenses_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_expenses")),
        sa.UniqueConstraint(
            "business_id",
            "id",
            name=op.f("uq_expenses_business_id_id"),
        ),
    )
    op.create_index(
        "ix_expenses_business_period",
        "expenses",
        ["business_id", "period_start"],
        unique=False,
    )
    op.create_table(
        "ingredients",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("base_unit", sa.String(length=16), nullable=False),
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
            name=op.f("fk_ingredients_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ingredients")),
        sa.UniqueConstraint(
            "business_id",
            "id",
            name=op.f("uq_ingredients_business_id_id"),
        ),
        sa.UniqueConstraint(
            "business_id",
            "name",
            name=op.f("uq_ingredients_business_id_name"),
        ),
    )
    op.create_index(
        "ix_ingredients_business_id",
        "ingredients",
        ["business_id"],
        unique=False,
    )
    op.create_table(
        "media_assets",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("type", sa.String(length=40), nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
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
            name=op.f("fk_media_assets_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_media_assets")),
        sa.UniqueConstraint(
            "business_id",
            "id",
            name=op.f("uq_media_assets_business_id_id"),
        ),
        sa.UniqueConstraint(
            "business_id",
            "storage_key",
            name=op.f("uq_media_assets_business_id_storage_key"),
        ),
    )
    op.create_index(
        "ix_media_assets_business_id",
        "media_assets",
        ["business_id"],
        unique=False,
    )
    op.create_table(
        "memberships",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.CheckConstraint(
            "role IN ('owner')",
            name=op.f("ck_memberships_supported_role"),
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_memberships_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_memberships_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "business_id", name=op.f("pk_memberships")),
    )
    op.create_table(
        "pending_actions",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("action_type", sa.String(length=80), nullable=False),
        sa.Column("preview", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("idempotency_key", sa.String(length=100), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'confirmed', 'rejected', 'expired')",
            name=op.f("ck_pending_actions_supported_status"),
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_pending_actions_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_pending_actions_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pending_actions")),
        sa.UniqueConstraint(
            "business_id",
            "id",
            name=op.f("uq_pending_actions_business_id_id"),
        ),
        sa.UniqueConstraint(
            "business_id",
            "idempotency_key",
            name=op.f("uq_pending_actions_business_id_idempotency_key"),
        ),
    )
    op.create_index(
        "ix_pending_actions_business_id",
        "pending_actions",
        ["business_id"],
        unique=False,
    )
    op.create_table(
        "purchases",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column(
            "purchased_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("supplier_note", sa.String(length=255), nullable=True),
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
            name=op.f("fk_purchases_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchases")),
        sa.UniqueConstraint(
            "business_id",
            "id",
            name=op.f("uq_purchases_business_id_id"),
        ),
    )
    op.create_index(
        "ix_purchases_business_date",
        "purchases",
        ["business_id", "purchased_at"],
        unique=False,
    )
    op.create_table(
        "sales",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column(
            "sold_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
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
            name=op.f("fk_sales_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sales")),
        sa.UniqueConstraint("business_id", "id", name=op.f("uq_sales_business_id_id")),
    )
    op.create_index(
        "ix_sales_business_date",
        "sales",
        ["business_id", "sold_at"],
        unique=False,
    )
    op.create_table(
        "chat_messages",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("thread_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=24), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("modality", sa.String(length=24), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "role IN ('user', 'assistant', 'system')",
            name=op.f("ck_chat_messages_supported_role"),
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "thread_id"],
            ["chat_threads.business_id", "chat_threads.id"],
            name="fk_message_thread_same_business",
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_chat_messages_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_messages")),
        sa.UniqueConstraint(
            "business_id",
            "id",
            name=op.f("uq_chat_messages_business_id_id"),
        ),
    )
    op.create_index(
        "ix_chat_messages_business_id",
        "chat_messages",
        ["business_id"],
        unique=False,
    )
    op.create_index(
        "ix_chat_messages_thread_date",
        "chat_messages",
        ["thread_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "products",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("photo_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "photo_id"],
            ["media_assets.business_id", "media_assets.id"],
            name="fk_product_photo_same_business",
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_products_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
        sa.UniqueConstraint(
            "business_id",
            "id",
            name=op.f("uq_products_business_id_id"),
        ),
        sa.UniqueConstraint(
            "business_id",
            "name",
            name=op.f("uq_products_business_id_name"),
        ),
    )
    op.create_index(
        "ix_products_business_id",
        "products",
        ["business_id"],
        unique=False,
    )
    op.create_table(
        "purchase_lines",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("purchase_id", sa.Uuid(), nullable=False),
        sa.Column("ingredient_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("unit", sa.String(length=16), nullable=False),
        sa.Column("total_price", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "quantity > 0",
            name=op.f("ck_purchase_lines_positive_quantity"),
        ),
        sa.CheckConstraint(
            "total_price >= 0",
            name=op.f("ck_purchase_lines_nonnegative_total"),
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "ingredient_id"],
            ["ingredients.business_id", "ingredients.id"],
            name="fk_purchase_line_ingredient_same_business",
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "purchase_id"],
            ["purchases.business_id", "purchases.id"],
            name="fk_purchase_line_purchase_same_business",
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_purchase_lines_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_purchase_lines")),
        sa.UniqueConstraint(
            "business_id",
            "id",
            name=op.f("uq_purchase_lines_business_id_id"),
        ),
    )
    op.create_index(
        "ix_purchase_lines_business_id",
        "purchase_lines",
        ["business_id"],
        unique=False,
    )
    op.create_table(
        "recipe_versions",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("yield_units", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("preparation", sa.Text(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "version_number > 0",
            name=op.f("ck_recipe_versions_positive_version"),
        ),
        sa.CheckConstraint(
            "yield_units > 0",
            name=op.f("ck_recipe_versions_positive_yield"),
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "product_id"],
            ["products.business_id", "products.id"],
            name="fk_recipe_product_same_business",
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_recipe_versions_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recipe_versions")),
        sa.UniqueConstraint(
            "business_id",
            "id",
            name=op.f("uq_recipe_versions_business_id_id"),
        ),
        sa.UniqueConstraint(
            "business_id",
            "product_id",
            "version_number",
            name=op.f("uq_recipe_versions_business_id_product_id_version_number"),
        ),
    )
    op.create_index(
        "ix_recipe_versions_business_id",
        "recipe_versions",
        ["business_id"],
        unique=False,
    )
    op.create_table(
        "sale_lines",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("sale_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("units", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column(
            "unit_cost_snapshot",
            sa.Numeric(precision=18, scale=2),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "unit_cost_snapshot >= 0",
            name=op.f("ck_sale_lines_nonnegative_cost"),
        ),
        sa.CheckConstraint(
            "unit_price >= 0",
            name=op.f("ck_sale_lines_nonnegative_price"),
        ),
        sa.CheckConstraint("units > 0", name=op.f("ck_sale_lines_positive_units")),
        sa.ForeignKeyConstraint(
            ["business_id", "product_id"],
            ["products.business_id", "products.id"],
            name="fk_sale_line_product_same_business",
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "sale_id"],
            ["sales.business_id", "sales.id"],
            name="fk_sale_line_sale_same_business",
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_sale_lines_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sale_lines")),
        sa.UniqueConstraint(
            "business_id",
            "id",
            name=op.f("uq_sale_lines_business_id_id"),
        ),
    )
    op.create_index(
        "ix_sale_lines_business_id",
        "sale_lines",
        ["business_id"],
        unique=False,
    )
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
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_production_sheets_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_production_sheets")),
        sa.UniqueConstraint(
            "business_id",
            "id",
            name=op.f("uq_production_sheets_business_id_id"),
        ),
    )
    op.create_index(
        "ix_production_sheets_business_id",
        "production_sheets",
        ["business_id"],
        unique=False,
    )
    op.create_table(
        "recipe_items",
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("recipe_version_id", sa.Uuid(), nullable=False),
        sa.Column("ingredient_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("unit", sa.String(length=16), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "quantity > 0",
            name=op.f("ck_recipe_items_positive_quantity"),
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "ingredient_id"],
            ["ingredients.business_id", "ingredients.id"],
            name="fk_recipe_item_ingredient_same_business",
        ),
        sa.ForeignKeyConstraint(
            ["business_id", "recipe_version_id"],
            ["recipe_versions.business_id", "recipe_versions.id"],
            name="fk_recipe_item_version_same_business",
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_recipe_items_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recipe_items")),
        sa.UniqueConstraint(
            "business_id",
            "id",
            name=op.f("uq_recipe_items_business_id_id"),
        ),
    )
    op.create_index(
        "ix_recipe_items_business_id",
        "recipe_items",
        ["business_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop the database tables in reverse dependency order."""
    # Remove child records before their parent records.
    op.drop_index("ix_recipe_items_business_id", table_name="recipe_items")
    op.drop_table("recipe_items")
    op.drop_index("ix_production_sheets_business_id", table_name="production_sheets")
    op.drop_table("production_sheets")
    op.drop_index("ix_sale_lines_business_id", table_name="sale_lines")
    op.drop_table("sale_lines")
    op.drop_index("ix_recipe_versions_business_id", table_name="recipe_versions")
    op.drop_table("recipe_versions")
    op.drop_index("ix_purchase_lines_business_id", table_name="purchase_lines")
    op.drop_table("purchase_lines")
    op.drop_index("ix_products_business_id", table_name="products")
    op.drop_table("products")
    op.drop_index("ix_chat_messages_thread_date", table_name="chat_messages")
    op.drop_index("ix_chat_messages_business_id", table_name="chat_messages")
    op.drop_table("chat_messages")
    op.drop_index("ix_sales_business_date", table_name="sales")
    op.drop_table("sales")
    op.drop_index("ix_purchases_business_date", table_name="purchases")
    op.drop_table("purchases")
    op.drop_index("ix_pending_actions_business_id", table_name="pending_actions")
    op.drop_table("pending_actions")
    op.drop_table("memberships")
    op.drop_index("ix_media_assets_business_id", table_name="media_assets")
    op.drop_table("media_assets")
    op.drop_index("ix_ingredients_business_id", table_name="ingredients")
    op.drop_table("ingredients")
    op.drop_index("ix_expenses_business_period", table_name="expenses")
    op.drop_table("expenses")
    op.drop_index("ix_chat_threads_business_id", table_name="chat_threads")
    op.drop_table("chat_threads")
    op.drop_index("ix_audit_events_business_date", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index("ix_assistant_settings_business_id", table_name="assistant_settings")
    op.drop_table("assistant_settings")
    op.drop_table("users")
    op.drop_table("businesses")
