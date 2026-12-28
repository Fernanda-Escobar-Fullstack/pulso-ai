"""Define validated HTTP data for assistant endpoints."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from pulso.application.assistant_models import (
    AssistantReplyData,
    AssistantSettingsData,
    ChatThreadData,
    PendingActionData,
)


class PendingActionResponse(BaseModel):
    """Show the exact preview that needs human confirmation."""

    id: UUID
    action_type: str
    preview: dict[str, object]
    status: str

    @classmethod
    def from_record(cls, action: PendingActionData) -> "PendingActionResponse":
        """Convert application data to an HTTP response."""

        return cls(
            id=action.id,
            action_type=action.action_type,
            preview=action.preview,
            status=action.status,
        )


class AssistantMessageResponse(BaseModel):
    """Return validated assistant text and optional extracted data."""

    thread_id: UUID
    text: str
    modality: Literal["text", "image", "audio", "mixed"]
    transcription: str | None = None
    extracted_data: dict[str, object] | None = None
    pending_action: PendingActionResponse | None = None
    metadata: dict[str, object] = Field(default_factory=dict)

    @classmethod
    def from_record(cls, reply: AssistantReplyData) -> "AssistantMessageResponse":
        """Convert the harness result to a public response."""

        pending = (
            PendingActionResponse.from_record(reply.pending_action)
            if reply.pending_action is not None
            else None
        )
        return cls(
            thread_id=reply.thread_id,
            text=reply.text,
            modality=reply.modality,
            transcription=reply.transcription,
            extracted_data=reply.extracted_data,
            pending_action=pending,
            metadata=reply.metadata,
        )


class ChatMessageResponse(BaseModel):
    """Return one persisted user or assistant message."""

    id: UUID
    role: str
    text: str
    modality: str
    created_at: datetime
    details: dict[str, object] | None = None
    pending_action: PendingActionResponse | None = None


class ChatThreadResponse(BaseModel):
    """Return one conversation tab with ordered messages."""

    id: UUID
    tab: str
    created_at: datetime
    messages: list[ChatMessageResponse]

    @classmethod
    def from_record(cls, thread: ChatThreadData) -> "ChatThreadResponse":
        """Convert one stored thread to an HTTP response."""

        return cls(
            id=thread.id,
            tab=thread.tab,
            created_at=datetime.fromisoformat(thread.created_at),
            messages=[
                ChatMessageResponse(
                    id=item.id,
                    role=item.role,
                    text=item.text,
                    modality=item.modality,
                    created_at=datetime.fromisoformat(item.created_at),
                    details=item.details,
                    pending_action=(
                        None
                        if item.pending_action is None
                        else PendingActionResponse.from_record(item.pending_action)
                    ),
                )
                for item in thread.messages
            ],
        )


class ActionResultResponse(BaseModel):
    """Return the result of confirming one pending action."""

    message: str
    result: dict[str, object]


class PendingActionCorrectionRequest(BaseModel):
    """Validate a corrected preview before confirmation."""

    preview: dict[str, object]


class SystemPromptUpdateRequest(BaseModel):
    """Validate editable administrator guidance."""

    system_prompt: str = Field(min_length=1, max_length=12000)


class AssistantSettingsUpdateRequest(BaseModel):
    """Only business instructions are editable through the application."""

    model_config = {"extra": "forbid"}
    system_prompt: str = Field(min_length=1, max_length=4000)


class AssistantSettingsResponse(BaseModel):
    """Return the active protected assistant configuration."""

    prompt_version: str
    model_id: str
    temperature: float
    max_output_tokens: int
    system_prompt: str

    @classmethod
    def from_record(
        cls, settings: AssistantSettingsData
    ) -> "AssistantSettingsResponse":
        """Convert active settings to an HTTP response."""

        return cls(
            prompt_version=settings.prompt_version,
            model_id=settings.model_id,
            temperature=settings.temperature,
            max_output_tokens=settings.max_output_tokens,
            system_prompt=settings.system_prompt,
        )


class ModelInformationResponse(BaseModel):
    """Describe one configured model and its supported capabilities."""

    id: str
    provider: str
    active: bool
    configurable_parameters: list[str]
    input_modalities: list[str]
    output_modalities: list[str]
    supports_structured_output: bool
    supports_tool_calling: bool
    supports_streaming: bool
