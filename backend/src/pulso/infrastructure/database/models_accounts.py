"""Store people, businesses, and business ownership."""

from uuid import UUID

from sqlalchemy import JSON, CheckConstraint, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from pulso.infrastructure.database.base import Base, IdentifierMixin


class User(IdentifierMixin, Base):
    """Store an account without saving a plain-text password."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)


class Business(IdentifierMixin, Base):
    """Store the name and currency of one food business."""

    __tablename__ = "businesses"
    __table_args__ = (CheckConstraint("length(currency) = 3", name="currency_length"),)

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    business_type: Mapped[str] = mapped_column(
        String(80), default="food_business", nullable=False
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    preferences: Mapped[dict[str, object]] = mapped_column(
        JSON, default=dict, nullable=False
    )


class Membership(Base):
    """Connect a user to a business with a limited role."""

    __tablename__ = "memberships"
    __table_args__ = (
        CheckConstraint(
            "role IN ('owner', 'admin', 'member')",
            name="supported_role",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        primary_key=True,
    )
    role: Mapped[str] = mapped_column(String(20), default="owner", nullable=False)
