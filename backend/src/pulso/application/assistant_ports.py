"""Describe assistant dependencies without concrete storage or providers."""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from pulso.application.assistant_models import (
    AssistantModelRequest,
    AssistantModelResult,
    AssistantSettingsData,
    ChatThreadData,
    ConversationTurn,
    PendingActionData,
)
from pulso.application.assistant_tools import ToolDefinition


class AssistantModelGateway(Protocol):
    """Generate a structured assistant decision through one provider."""

    def generate_plan(
        self,
        request: AssistantModelRequest,
        *,
        settings: AssistantSettingsData,
        tools: tuple[ToolDefinition, ...],
    ) -> AssistantModelResult:
        """Return a validated plan without executing provider tool calls."""
        ...

    def stream_text(
        self, request: AssistantModelRequest, *, settings: AssistantSettingsData
    ) -> Iterable[str]:
        """Yield a safe text answer as the provider generates it."""
        ...


class AssistantRequestLimiter(Protocol):
    """Limit provider use for one account and business."""

    def check(self, *, user_id: UUID, business_id: UUID) -> None:
        """Reject excessive assistant requests without reading their content."""
        ...


class AssistantRepository(Protocol):
    """Persist assistant state while enforcing business and user filters."""

    def get_or_create_thread(
        self, *, business_id: UUID, user_id: UUID, thread_id: UUID | None, tab: str
    ) -> UUID:
        """Return a user-owned thread or create one."""
        ...

    def add_message(
        self,
        *,
        business_id: UUID,
        thread_id: UUID,
        role: str,
        text: str,
        modality: str,
        response_data: dict[str, object] | None = None,
    ) -> None:
        """Save one conversation message."""
        ...

    def commit_stream(self) -> None:
        """Commit messages created after a streaming response starts."""
        ...

    def recent_turns(
        self, *, business_id: UUID, user_id: UUID, thread_id: UUID, limit: int
    ) -> tuple[ConversationTurn, ...]:
        """Return the latest messages in chronological order."""
        ...

    def retrieve_context(
        self, *, business_id: UUID, user_id: UUID, thread_id: UUID, query: str
    ) -> str:
        """Retrieve exact business records without embeddings."""
        ...

    def financial_results(
        self, *, business_id: UUID, period_start: date, period_end: date
    ) -> tuple[str, dict[str, object]]:
        """Read immutable sale snapshots and operating expenses."""
        ...

    def prepare_preview(
        self,
        *,
        business_id: UUID,
        action_type: str,
        preview: dict[str, object],
        actor_id: UUID | None = None,
    ) -> dict[str, object]:
        """Resolve missing sale prices before human review."""
        ...

    def quote_recipe(
        self, *, business_id: UUID, values: dict[str, object]
    ) -> tuple[str, dict[str, object]]:
        """Read the exact cost of a recipe draft without saving it."""
        ...

    def pricing_advice(
        self, *, business_id: UUID, product_id: UUID, target_margin: Decimal | None
    ) -> tuple[str, dict[str, object]]:
        """Read exact price scenarios without saving a selling price."""
        ...

    def product_finances(
        self, *, business_id: UUID, product_id: UUID
    ) -> tuple[str, dict[str, object]]:
        """Return exact product amounts from scoped records."""
        ...

    def active_settings(self, *, business_id: UUID) -> AssistantSettingsData | None:
        """Return the latest saved settings for the business."""
        ...

    def record_usage(
        self,
        *,
        business_id: UUID,
        user_id: UUID,
        thread_id: UUID,
        model_id: str,
        status: str,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        total_tokens: int | None = None,
    ) -> None:
        """Save real provider counts and safe result status."""
        ...

    def register_media(
        self,
        *,
        business_id: UUID,
        media_type: str,
        storage_key: str,
        user_id: UUID | None = None,
        thread_id: UUID | None = None,
        name: str | None = None,
        size_bytes: int | None = None,
    ) -> UUID:
        """Save private metadata for one uploaded file."""
        ...

    def create_pending_action(
        self,
        *,
        business_id: UUID,
        actor_id: UUID,
        action_type: str,
        preview: dict[str, object],
        idempotency_key: str,
    ) -> PendingActionData:
        """Save one idempotent action preview."""
        ...

    def get_pending_action(
        self, *, business_id: UUID, actor_id: UUID, action_id: UUID
    ) -> PendingActionData:
        """Return one action preview owned by the current user."""
        ...

    def update_pending_action(
        self,
        *,
        business_id: UUID,
        actor_id: UUID,
        action_id: UUID,
        preview: dict[str, object],
    ) -> PendingActionData:
        """Replace a pending preview with corrected validated data."""
        ...

    def confirm_action(
        self, *, business_id: UUID, actor_id: UUID, action_id: UUID
    ) -> tuple[str, dict[str, object]]:
        """Execute one pending action exactly once."""
        ...

    def reject_action(
        self, *, business_id: UUID, actor_id: UUID, action_id: UUID
    ) -> PendingActionData:
        """Cancel one pending action without changing business records."""
        ...

    def record_security_event(
        self, *, business_id: UUID, actor_id: UUID, reason: str
    ) -> None:
        """Store a safe event name without private message contents."""
        ...


class AssistantSettingsRepository(Protocol):
    """Store protected versioned assistant settings."""

    def active_settings(self, *, business_id: UUID) -> AssistantSettingsData | None:
        """Return the latest settings row."""
        ...

    def save_settings(
        self,
        *,
        business_id: UUID,
        actor_id: UUID,
        settings: AssistantSettingsData,
        change_type: str,
    ) -> AssistantSettingsData:
        """Append one configuration version and audit event."""
        ...

    def list_settings(self, *, business_id: UUID) -> tuple[AssistantSettingsData, ...]:
        """Return every stored configuration version."""
        ...


class AssistantHistoryRepository(Protocol):
    """Read conversation history without depending on other assistant storage."""

    def list_threads(
        self, *, business_id: UUID, user_id: UUID
    ) -> tuple[ChatThreadData, ...]:
        """Return only the current user's conversations."""
        ...


class AssistantMediaStorage(Protocol):
    """Store private uploaded bytes outside the conversation database."""

    def save(self, *, business_id: UUID, name: str, data: bytes) -> str:
        """Return a private storage key for one validated file."""
        ...
