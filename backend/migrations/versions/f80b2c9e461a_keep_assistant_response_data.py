"""Keep safe extraction data and pending action references in chat history."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f80b2c9e461a"
down_revision: str | Sequence[str] | None = "f29a10b7d831"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Leave old messages unchanged and allow safe data on new responses."""

    op.add_column("chat_messages", sa.Column("response_data", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Remove only the added optional response data."""

    with op.batch_alter_table("chat_messages") as batch:
        batch.drop_column("response_data")
