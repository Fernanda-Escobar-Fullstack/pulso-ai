"""Add private attachment metadata, profile names, and provider counters."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a19b7e540c32"
down_revision: str | Sequence[str] | None = "f80b2c9e461a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Keep existing accounts, media, chats, and business records."""

    op.add_column("users", sa.Column("display_name", sa.String(120), nullable=True))
    with op.batch_alter_table("media_assets") as batch:
        batch.add_column(sa.Column("uploaded_by", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("thread_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("original_name", sa.String(255), nullable=True))
        batch.add_column(sa.Column("size_bytes", sa.Integer(), nullable=True))
        batch.add_column(
            sa.Column(
                "is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()
            )
        )
        batch.create_foreign_key("fk_media_uploader", "users", ["uploaded_by"], ["id"])
        batch.create_foreign_key(
            "fk_media_thread", "chat_threads", ["thread_id"], ["id"]
        )
    op.create_table(
        "ai_usage",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "business_id", sa.Uuid(), sa.ForeignKey("businesses.id"), nullable=False
        ),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "thread_id", sa.Uuid(), sa.ForeignKey("chat_threads.id"), nullable=False
        ),
        sa.Column("model_id", sa.String(120), nullable=False),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_ai_usage_business_id", "ai_usage", ["business_id"])


def downgrade() -> None:
    """Remove only the added workspace metadata."""

    op.drop_table("ai_usage")
    with op.batch_alter_table("media_assets") as batch:
        batch.drop_constraint("fk_media_uploader", type_="foreignkey")
        batch.drop_constraint("fk_media_thread", type_="foreignkey")
        for column in (
            "uploaded_by",
            "thread_id",
            "original_name",
            "size_bytes",
            "is_deleted",
        ):
            batch.drop_column(column)
    op.drop_column("users", "display_name")
