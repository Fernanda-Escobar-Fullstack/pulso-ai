"""Check safe request IDs, JSON logs, and operation timing events."""

import json
import logging
from collections.abc import Iterator
from io import StringIO
from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from pulso.core.config import Settings
from pulso.observability.events import track_ai_call, track_tool_execution
from pulso.observability.logging import SafeJsonFormatter, write_event


@pytest.fixture
def log_buffer() -> Iterator[StringIO]:
    """Capture application events without writing any real user information."""

    # Use a separate handler to read the JSON events in tests.
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(SafeJsonFormatter())
    logger = logging.getLogger("pulso")
    logger.addHandler(handler)
    try:
        yield stream
    finally:
        # Remove the test handler so other tests keep their normal logs.
        logger.removeHandler(handler)
        handler.close()


def _events(stream: StringIO) -> list[dict[str, object]]:
    """Read one JSON object for each captured log entry."""

    return [
        cast(dict[str, object], json.loads(line))
        for line in stream.getvalue().splitlines()
    ]


def test_http_logs_do_not_expose_query_or_credentials(
    api_client: TestClient, log_buffer: StringIO
) -> None:
    """Record the HTTP route and timing without sensitive request values."""

    response = api_client.post(
        "/api/v1/auth/login?access_token=never_log_me",
        json={"email": "private@example.com", "password": "secret_password_123"},
        headers={"X-Request-ID": "request_42"},
    )
    assert response.status_code == 401
    assert response.headers["X-Request-ID"] == "request_42"

    # The route template is safe, but query strings and bodies are not.
    events = _events(log_buffer)
    assert events[-1]["event"] == "http_request_completed"
    assert events[-1]["route"] == "/api/v1/auth/login"
    assert events[-1]["request_id"] == "request_42"
    assert events[-1]["status_code"] == 401
    assert isinstance(events[-1]["duration_ms"], (float, int))
    for private_value in ("private@example.com", "secret_password_123", "never_log_me"):
        assert private_value not in log_buffer.getvalue()


def test_unsafe_request_id_is_replaced(
    client: TestClient, log_buffer: StringIO
) -> None:
    """Reject correlation IDs that could contain unsafe log text."""

    response = client.get(
        "/api/v1/health?secret=query_value",
        headers={"X-Request-ID": "unsafe=private_value"},
    )
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] != "unsafe=private_value"
    assert len(response.headers["X-Request-ID"]) == 32
    assert "query_value" not in log_buffer.getvalue()
    assert "unsafe=private_value" not in log_buffer.getvalue()


def test_unexpected_errors_do_not_show_sensitive_details(
    client: TestClient, log_buffer: StringIO
) -> None:
    """Return a safe error and record only the error category."""

    app = cast(FastAPI, client.app)

    # Raise a private error to check that its contents stay hidden.
    @app.get("/api/v1/test-internal-error")
    def fail_with_private_message() -> None:
        """Raise an exception containing a test-only secret."""

        raise RuntimeError("DATABASE_PASSWORD=never_expose_this")

    response = client.get("/api/v1/test-internal-error")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_server_error"
    assert response.headers.get("X-Request-ID")
    assert "never_expose_this" not in response.text
    assert "never_expose_this" not in log_buffer.getvalue()
    assert _events(log_buffer)[-1]["error_type"] == "RuntimeError"


def test_logging_filters_unapproved_fields(log_buffer: StringIO) -> None:
    """Discard unexpected log fields even if a caller supplies them."""

    write_event(
        "safe_event",
        request_id="request_7",
        password="private-password",
        authorization="Bearer private-token",
    )
    event = _events(log_buffer)[-1]
    assert event["request_id"] == "request_7"
    assert "password" not in event
    assert "authorization" not in event
    assert "private-token" not in log_buffer.getvalue()


def test_ai_and_tool_events_record_only_operational_data(log_buffer: StringIO) -> None:
    """Record model usage and tool timing without private inputs."""

    # The provider sets token counts only when it returns usage data.
    with track_ai_call(provider="gemini", request_id="request_8") as usage:
        usage.input_tokens = 10
        usage.output_tokens = 20

    # The tool trace records a fixed tool identifier and its result.
    with track_tool_execution(tool="cost_calculation", request_id="request_8"):
        pass

    ai_event, tool_event = _events(log_buffer)[-2:]
    assert ai_event["provider"] == "gemini"
    assert ai_event["input_tokens"] == 10
    assert ai_event["output_tokens"] == 20
    assert ai_event["success"] is True
    assert tool_event["tool"] == "cost_calculation"
    assert tool_event["success"] is True
    assert ai_event["request_id"] == tool_event["request_id"]


def test_failed_ai_call_does_not_log_exception_text(log_buffer: StringIO) -> None:
    """Record an unsuccessful provider operation without its error message."""

    with pytest.raises(RuntimeError, match="private-answer"):
        with track_ai_call(provider="gemini", request_id="request_9"):
            raise RuntimeError("private-answer")

    event = _events(log_buffer)[-1]
    assert event["success"] is False
    assert "private-answer" not in log_buffer.getvalue()


def test_token_counts_cannot_be_negative(log_buffer: StringIO) -> None:
    """Reject invalid token counts instead of reporting bad usage data."""

    with pytest.raises(ValueError, match="Token counts"):
        with track_ai_call(provider="gemini") as usage:
            usage.input_tokens = -1
    assert _events(log_buffer)[-1]["success"] is False


def test_log_level_must_be_supported() -> None:
    """Reject invalid settings before the application starts."""

    with pytest.raises(ValidationError):
        Settings.model_validate({"log_level": "TRACE"})


def test_failed_tool_execution_records_failure(log_buffer: StringIO) -> None:
    """Keep failed tool arguments and exception details out of logs."""

    # Only the approved tool name and failure state may be recorded.
    with pytest.raises(RuntimeError, match="hidden-value"):
        with track_tool_execution(tool="ingredient_lookup"):
            raise RuntimeError("hidden-value")

    event = _events(log_buffer)[-1]
    assert event["success"] is False
    assert event["tool"] == "ingredient_lookup"
    assert "hidden-value" not in log_buffer.getvalue()


def test_dynamic_log_values_cannot_become_public_text(log_buffer: StringIO) -> None:
    """Reject unexpected event names and unsafe request identifiers."""

    write_event("token=very-private", request_id="secret=never-show")
    event = _events(log_buffer)[-1]
    assert event["event"] == "unknown_event"
    assert "request_id" not in event
    assert "very-private" not in log_buffer.getvalue()
    assert "never-show" not in log_buffer.getvalue()
