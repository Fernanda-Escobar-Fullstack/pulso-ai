"""Use typed business plans and real text fragments in the same streamed turn."""

from collections.abc import Iterable
from typing import Protocol, runtime_checkable

from pulso.application.assistant_models import (
    AssistantModelRequest,
    AssistantPlanChunk,
    AssistantSettingsData,
)
from pulso.application.assistant_tools import ToolDefinition


@runtime_checkable
class PlanStreamingGateway(Protocol):
    """Describe optional structured streaming supported by Gemini."""

    def stream_plan(
        self,
        request: AssistantModelRequest,
        *,
        settings: AssistantSettingsData,
        tools: tuple[ToolDefinition, ...],
    ) -> Iterable[AssistantPlanChunk]: ...
