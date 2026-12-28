"""Add safe operational tracking to an injected model gateway."""

from pulso.application.ai_service import ModelGateway, ModelReply
from pulso.observability.events import ProviderName, track_ai_call


class ObservedModelGateway:
    """Measure provider calls without logging messages or responses."""

    def __init__(self, gateway: ModelGateway, provider: ProviderName) -> None:
        """Receive a provider gateway and its approved name."""

        self._gateway = gateway
        self._provider = provider

    def generate(self, message: str) -> ModelReply:
        """Call the provider and record timing, outcome, and token use."""

        # The tracker receives no private prompt or response content.
        with track_ai_call(provider=self._provider) as usage:
            reply = self._gateway.generate(message)
            usage.input_tokens = reply.input_tokens
            usage.output_tokens = reply.output_tokens
            return reply
