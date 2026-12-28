"""Store chats, messages, media files, and safe production sheets."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from pulso.infrastructure.database.base import Base, CreatedAtMixin, IdentifierMixin


class ChatThread(IdentifierMixin, CreatedAtMixin, Base):
    """Group the messages for one business conversation."""

    __tablename__ = "chat_threads"
    __table_args__ = (
        UniqueConstraint("business_id", "id"),
        Index("ix_chat_threads_business_id", "business_id"),
        Index("ix_chat_threads_user_id", "user_id"),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE")
    )
    user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    tab: Mapped[str] = mapped_column(String(50), nullable=False)


class ChatMessage(IdentifierMixin, Base):
    """Store one message with its role and input type."""

    __tablename__ = "chat_messages"
    __table_args__ = (
        UniqueConstraint("business_id", "id"),
        ForeignKeyConstraint(
            ["business_id", "thread_id"],
            ["chat_threads.business_id", "chat_threads.id"],
            name="fk_message_thread_same_business",
        ),
        CheckConstraint(
            "role IN ('user', 'assistant', 'system')", name="supported_role"
        ),
        Index("ix_chat_messages_thread_date", "thread_id", "created_at"),
        Index("ix_chat_messages_business_id", "business_id"),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE")
    )
    thread_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    modality: Mapped[str] = mapped_column(String(24), nullable=False)
    response_data: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class MediaAsset(IdentifierMixin, CreatedAtMixin, Base):
    """Track a private media file without publishing its contents."""

    __tablename__ = "media_assets"
    __table_args__ = (
        UniqueConstraint("business_id", "id"),
        UniqueConstraint("business_id", "storage_key"),
        Index("ix_media_assets_business_id", "business_id"),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE")
    )
    type: Mapped[str] = mapped_column(String(40), nullable=False)
    uploaded_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    thread_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("chat_threads.id"), nullable=True
    )
    original_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)


class AiUsage(IdentifierMixin, CreatedAtMixin, Base):
    """Store provider counts without prompts, answers, or secrets."""

    __tablename__ = "ai_usage"

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("businesses.id"), index=True
    )
    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"))
    thread_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("chat_threads.id")
    )
    model_id: Mapped[str] = mapped_column(String(120))
    provider: Mapped[str] = mapped_column(String(30), default="gemini")
    status: Mapped[str] = mapped_column(String(30))
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
