"""Measure AI provider and tool operations without storing private content."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from time import perf_counter
from typing import Literal

from pulso.observability.logging import new_request_id, write_event

ProviderName = Literal["gemini", "ollama"]
APPROVED_TOOL_NAMES = {
    "ingredient_lookup",
    "expense_lookup",
    "cost_calculation",
    "create_ingredient",
    "create_product",
    "create_recipe",
    "create_expense",
    "create_sale",
    "calculate_unit_cost",
    "calculate_contribution",
    "calculate_break_even",
    "calculate_profit",
    "confirmed_assistant_action",
}


@dataclass(slots=True)
class TokenUsage:
    """Hold optional token counts returned by an AI provider."""

    input_tokens: int | None = None
    output_tokens: int | None = None


def _validate_tokens(usage: TokenUsage) -> None:
    """Reject invalid usage numbers before they reach a log entry."""

    # Providers may omit counts, but a supplied count cannot be negative.
    for count in (usage.input_tokens, usage.output_tokens):
        if count is not None and count < 0:
            raise ValueError("Token counts must be nonnegative")


@contextmanager
def track_ai_call(
    *, provider: ProviderName, request_id: str | None = None
) -> Iterator[TokenUsage]:
    """Record elapsed time, outcome, and optional provider token counts."""

    # Use the same request ID when one is supplied by the HTTP layer.
    trace_id = new_request_id(request_id)
    usage = TokenUsage()
    started = perf_counter()
    success = False
    try:
        # The caller performs its provider operation inside this block.
        yield usage
        _validate_tokens(usage)
        success = True
    finally:
        # Never write prompts, generated answers, keys, or exception messages.
        write_event(
            "ai_call_completed",
            request_id=trace_id,
            provider=provider,
            success=success,
            duration_ms=round((perf_counter() - started) * 1000, 2),
            input_tokens=usage.input_tokens if success else None,
            output_tokens=usage.output_tokens if success else None,
        )


@contextmanager
def track_tool_execution(*, tool: str, request_id: str | None = None) -> Iterator[None]:
    """Record a tool's elapsed time and outcome, but not its arguments."""

    trace_id = new_request_id(request_id)
    safe_tool = tool if tool in APPROVED_TOOL_NAMES else "unknown_tool"
    started = perf_counter()
    success = False
    try:
        # The caller performs its tool operation inside this block.
        yield
        success = True
    finally:
        # Log the approved tool name only, not the input or output data.
        write_event(
            "tool_execution_completed",
            request_id=trace_id,
            tool=safe_tool,
            success=success,
            duration_ms=round((perf_counter() - started) * 1000, 2),
        )
