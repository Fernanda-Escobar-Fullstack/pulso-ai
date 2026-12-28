"""Add revocable user sessions and business member roles."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4a2f7c9d1e30"
down_revision: str | Sequence[str] | None = "fd99c668ec1d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create session storage and allow supported business roles."""

    # Store only token digests so raw bearer tokens are never saved.
    op.create_table(
        "auth_sessions",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "length(token_hash) = 64",
            name=op.f("ck_auth_sessions_token_hash_length"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_auth_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_auth_sessions_token_hash")),
    )
    op.create_index(
        op.f("ix_auth_sessions_user_id"), "auth_sessions", ["user_id"], unique=False
    )
    op.create_index(
        op.f("ix_auth_sessions_expires_at"),
        "auth_sessions",
        ["expires_at"],
        unique=False,
    )

    # Allow administrators and read-only members in addition to owners.
    with op.batch_alter_table("memberships") as batch_op:
        batch_op.drop_constraint(op.f("ck_memberships_supported_role"), type_="check")
        batch_op.create_check_constraint(
            "supported_role",
            "role IN ('owner', 'admin', 'member')",
        )


def downgrade() -> None:
    """Remove session storage and restore owner-only memberships."""

    # Refuse to remove roles while non-owner memberships still exist.
    connection = op.get_bind()
    non_owner_count: int = connection.execute(
        sa.text("SELECT count(*) FROM memberships WHERE role != 'owner'")
    ).scalar_one()
    if non_owner_count:
        raise RuntimeError("Remove non-owner memberships before downgrading")

    with op.batch_alter_table("memberships") as batch_op:
        batch_op.drop_constraint(op.f("ck_memberships_supported_role"), type_="check")
        batch_op.create_check_constraint("supported_role", "role IN ('owner')")

    op.drop_index(op.f("ix_auth_sessions_expires_at"), table_name="auth_sessions")
    op.drop_index(op.f("ix_auth_sessions_user_id"), table_name="auth_sessions")
    op.drop_table("auth_sessions")
