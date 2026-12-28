"""Define the application boundary used by future AI workflows."""

from dataclasses import dataclass
from typing import Protocol

from pulso.domain.exceptions import InvalidBusinessData


@dataclass(frozen=True, slots=True)
class ModelReply:
    """Hold safe model output and optional usage values."""

    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class ModelGateway(Protocol):
    """Describe one model provider without naming a vendor."""

    def generate(self, message: str) -> ModelReply:
        """Generate one response for validated application input."""

        ...


class AiService:
    """Keep model access behind an injected provider interface."""

    def __init__(self, gateway: ModelGateway) -> None:
        """Receive the model gateway used by this service."""

        self._gateway = gateway

    def reply(self, message: str) -> ModelReply:
        """Validate text before sending it to the model gateway."""

        # Empty input should never consume provider resources.
        clean_message = message.strip()
        if not clean_message:
            raise InvalidBusinessData("A model message cannot be empty")
        return self._gateway.generate(clean_message)
