"""Add user-owned conversations and versioned assistant prompts."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a72d6c814f20"
down_revision: str | Sequence[str] | None = "4a2f7c9d1e30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the fields required by assistant memory and settings history."""

    # Old conversations remain readable only after an owner is assigned.
    with op.batch_alter_table("chat_threads") as batch_op:
        batch_op.add_column(sa.Column("user_id", sa.Uuid(), nullable=True))
        batch_op.create_foreign_key(
            op.f("fk_chat_threads_user_id_users"),
            "users",
            ["user_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_index("ix_chat_threads_user_id", ["user_id"], unique=False)

    # Each row is one immutable configuration version.
    with op.batch_alter_table("assistant_settings") as batch_op:
        batch_op.add_column(
            sa.Column("system_prompt", sa.Text(), server_default="", nullable=False)
        )
        batch_op.add_column(
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            )
        )


def downgrade() -> None:
    """Remove assistant history fields without changing older tables."""

    with op.batch_alter_table("assistant_settings") as batch_op:
        batch_op.drop_column("created_at")
        batch_op.drop_column("system_prompt")

    with op.batch_alter_table("chat_threads") as batch_op:
        batch_op.drop_index("ix_chat_threads_user_id")
        batch_op.drop_constraint(
            op.f("fk_chat_threads_user_id_users"), type_="foreignkey"
        )
        batch_op.drop_column("user_id")
