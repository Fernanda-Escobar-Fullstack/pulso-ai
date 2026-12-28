"""Store confirmations, protected settings, and safe audit records."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from pulso.infrastructure.database.base import Base, CreatedAtMixin, IdentifierMixin


class PendingAction(IdentifierMixin, CreatedAtMixin, Base):
    """Keep an action preview until the owner confirms or rejects it."""

    __tablename__ = "pending_actions"
    __table_args__ = (
        UniqueConstraint("business_id", "id"),
        UniqueConstraint("business_id", "idempotency_key"),
        CheckConstraint(
            "status IN ('pending', 'confirmed', 'rejected', 'expired')",
            name="supported_status",
        ),
        Index("ix_pending_actions_business_id", "business_id"),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE")
    )
    actor_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    action_type: Mapped[str] = mapped_column(String(80), nullable=False)
    preview: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class AssistantSetting(IdentifierMixin, CreatedAtMixin, Base):
    """Keep settings for a business or the system administrator."""

    __tablename__ = "assistant_settings"
    __table_args__ = (Index("ix_assistant_settings_business_id", "business_id"),)

    business_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=True,
    )
    admin_scope: Mapped[str | None] = mapped_column(String(50), nullable=True)
    prompt_version: Mapped[str] = mapped_column(String(60), nullable=False)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    params: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)


class AuditEvent(IdentifierMixin, Base):
    """Track a business action without storing secret values."""

    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_events_business_date", "business_id", "created_at"),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE")
    )
    actor_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
