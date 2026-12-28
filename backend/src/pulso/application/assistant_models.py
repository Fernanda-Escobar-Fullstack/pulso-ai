"""Define typed data shared by the assistant workflow."""

from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

MessageRole = Literal["user", "assistant"]
InputModality = Literal["text", "image", "audio", "mixed"]


@dataclass(frozen=True, slots=True)
class ConversationTurn:
    """Hold one safe conversation message sent to the model."""

    role: MessageRole
    text: str
    extracted_data: dict[str, object] | None = None
    transcription: str | None = None


@dataclass(frozen=True, slots=True)
class AssistantFile:
    """Hold one validated file in memory for a provider request."""

    name: str
    content_type: str
    data: bytes
    asset_id: UUID | None = None


class AssistantPlan(BaseModel):
    """Validate the decision returned by the model provider."""

    status: Literal["answer", "action", "reject"]
    message: str = Field(min_length=1, max_length=8000)
    clarification_question: str | None = Field(default=None, max_length=1000)
    tool_name: str | None = None
    tool_arguments: dict[str, object] | None = None
    transcription: str | None = Field(default=None, max_length=12000)
    extracted_data: dict[str, object] | None = None

    @model_validator(mode="after")
    def validate_action_fields(self) -> "AssistantPlan":
        """Require a complete tool request only for action plans."""

        if self.status == "action" and (
            self.tool_name is None or self.tool_arguments is None
        ):
            raise ValueError("Action plans require a tool name and arguments")
        if self.status != "action" and (
            self.tool_name is not None or self.tool_arguments is not None
        ):
            raise ValueError("Only action plans may request a tool")
        return self


@dataclass(frozen=True, slots=True)
class AssistantModelRequest:
    """Send validated instructions and context through a provider boundary."""

    system_instruction: str
    current_message: str
    context: str
    history: tuple[ConversationTurn, ...] = ()
    files: tuple[AssistantFile, ...] = ()


@dataclass(frozen=True, slots=True)
class AssistantModelResult:
    """Return one structured plan and optional provider usage."""

    plan: AssistantPlan
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class AssistantPlanChunk:
    """Carry public streamed text or the final validated plan."""

    text: str = ""
    result: AssistantModelResult | None = None


@dataclass(frozen=True, slots=True)
class AssistantSettingsData:
    """Hold the active versioned assistant configuration."""

    prompt_version: str
    model_id: str
    system_prompt: str
    temperature: float
    max_output_tokens: int


@dataclass(frozen=True, slots=True)
class PendingActionData:
    """Return a protected operation waiting for human confirmation."""

    id: UUID
    action_type: str
    preview: dict[str, object]
    status: str


@dataclass(frozen=True, slots=True)
class AssistantReplyData:
    """Return the complete validated result of one assistant request."""

    thread_id: UUID
    text: str
    modality: InputModality
    transcription: str | None = None
    extracted_data: dict[str, object] | None = None
    pending_action: PendingActionData | None = None
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ChatMessageData:
    """Return one persisted conversation message."""

    id: UUID
    role: str
    text: str
    modality: str
    created_at: str
    details: dict[str, object] | None = None
    pending_action: PendingActionData | None = None


@dataclass(frozen=True, slots=True)
class ChatThreadData:
    """Return one user-owned conversation and its messages."""

    id: UUID
    tab: str
    created_at: str
    messages: tuple[ChatMessageData, ...] = ()


@dataclass(frozen=True, slots=True)
class AssistantStreamPart:
    """Hold one real provider fragment and its optional usage counts."""

    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
