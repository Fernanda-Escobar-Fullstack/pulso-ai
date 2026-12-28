"""Check the independent finance and AI architecture boundaries."""

import json
import logging
from decimal import Decimal
from io import StringIO

import pytest

from pulso.application.ai_service import AiService, ModelReply
from pulso.domain.exceptions import InvalidBusinessData
from pulso.domain.finance import FinancialCalculator
from pulso.infrastructure.observed_model_gateway import ObservedModelGateway
from pulso.observability.logging import SafeJsonFormatter


class FakeModelGateway:
    """Return a fixed reply without a cloud provider."""

    def __init__(self) -> None:
        """Start without a received message."""

        self.received_message: str | None = None

    def generate(self, message: str) -> ModelReply:
        """Save the input and return controlled token values."""

        self.received_message = message
        return ModelReply(text="Safe reply", input_tokens=4, output_tokens=2)


def test_finance_calculations_are_exact_and_independent() -> None:
    """Calculate financial results with exact Decimal operations."""

    assert FinancialCalculator.unit_cost(Decimal("120"), Decimal("2")) == Decimal("60")
    assert FinancialCalculator.contribution(Decimal("70"), Decimal("45")) == Decimal(
        "25"
    )
    assert (
        FinancialCalculator.break_even_units(
            Decimal("1000"), Decimal("70"), Decimal("45")
        )
        == 40
    )
    assert FinancialCalculator.profit(
        Decimal("2500"), Decimal("900"), Decimal("1000")
    ) == Decimal("600")


@pytest.mark.parametrize(
    ("fixed_costs", "sale_price", "variable_cost"),
    [
        (Decimal("-1"), Decimal("10"), Decimal("5")),
        (Decimal("10"), Decimal("5"), Decimal("5")),
        (Decimal("10"), Decimal("4"), Decimal("5")),
    ],
)
def test_break_even_rejects_invalid_values(
    fixed_costs: Decimal,
    sale_price: Decimal,
    variable_cost: Decimal,
) -> None:
    """Reject negative costs and non-positive contribution."""

    with pytest.raises(InvalidBusinessData):
        FinancialCalculator.break_even_units(fixed_costs, sale_price, variable_cost)


def test_ai_provider_is_injected_and_observed() -> None:
    """Use a fake model while recording safe provider usage."""

    output = StringIO()
    handler = logging.StreamHandler(output)
    handler.setFormatter(SafeJsonFormatter())
    logger = logging.getLogger("pulso")
    logger.addHandler(handler)
    fake_gateway = FakeModelGateway()
    service = AiService(ObservedModelGateway(fake_gateway, "gemini"))

    try:
        reply = service.reply("  business question  ")
    finally:
        # Remove the test handler so later tests keep normal logging.
        logger.removeHandler(handler)
        handler.close()

    assert reply.text == "Safe reply"
    assert fake_gateway.received_message == "business question"
    event = json.loads(output.getvalue())
    assert event["event"] == "ai_call_completed"
    assert event["provider"] == "gemini"
    assert event["input_tokens"] == 4
    assert event["output_tokens"] == 2
    assert "business question" not in output.getvalue()


def test_ai_service_rejects_empty_input_without_provider_call() -> None:
    """Reject empty input before calling the model gateway."""

    gateway = FakeModelGateway()
    with pytest.raises(InvalidBusinessData):
        AiService(gateway).reply("   ")
    assert gateway.received_message is None
