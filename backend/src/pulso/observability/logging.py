"""Write JSON logs with only approved operational information."""

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Literal, TextIO
from uuid import uuid4

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]

# Never log request bodies, headers, tokens, emails, or raw URLs.
_ALLOWED_FIELDS = frozenset(
    {
        "request_id",
        "method",
        "route",
        "status_code",
        "duration_ms",
        "error_type",
        "provider",
        "success",
        "input_tokens",
        "output_tokens",
        "tool",
    }
)
_REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
_EVENT_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")
_ROUTE_PATTERN = re.compile(r"[A-Za-z0-9_/{}/-]{1,160}\Z")
_ERROR_TYPE_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}\Z")


class SafeStreamHandler(logging.StreamHandler[TextIO]):
    """Identify the handler used for safe application logs."""


class SafeJsonFormatter(logging.Formatter):
    """Convert log events into JSON without sensitive extra values."""

    def format(self, record: logging.LogRecord) -> str:
        """Keep only the event name and the allowed fields."""

        # These fields describe an operation without storing user data.
        # Only fixed event identifiers can become public log text.
        event = (
            record.msg
            if isinstance(record.msg, str) and _EVENT_PATTERN.fullmatch(record.msg)
            else "unknown_event"
        )
        payload: dict[str, object] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "event": event,
        }
        fields = getattr(record, "safe_fields", None)
        if isinstance(fields, dict):
            # Copy only known fields so accidental secrets cannot reach the logs.
            for field, value in fields.items():
                if field not in _ALLOWED_FIELDS:
                    continue
                if not isinstance(value, (str, int, float, bool)):
                    continue
                # Validate identifiers so a future caller cannot log private text.
                if field == "request_id" and not (
                    isinstance(value, str) and _REQUEST_ID_PATTERN.fullmatch(value)
                ):
                    continue
                if field == "route" and not (
                    isinstance(value, str) and _ROUTE_PATTERN.fullmatch(value)
                ):
                    continue
                if field == "error_type" and not (
                    isinstance(value, str) and _ERROR_TYPE_PATTERN.fullmatch(value)
                ):
                    continue
                if field == "provider" and value not in ("gemini", "ollama"):
                    continue
                if field == "tool" and value not in (
                    "ingredient_lookup",
                    "expense_lookup",
                    "cost_calculation",
                ):
                    continue
                if field == "method" and value not in (
                    "GET",
                    "POST",
                    "PUT",
                    "PATCH",
                    "DELETE",
                    "HEAD",
                    "OPTIONS",
                ):
                    continue
                payload[field] = value
        return json.dumps(payload, ensure_ascii=True, separators=(",", ":"))


def configure_logging(level: LogLevel) -> None:
    """Configure the application logger once per running process."""

    logger = logging.getLogger("pulso")
    logger.setLevel(level)
    logger.propagate = False

    # Keep the same handler if the application is built more than once.
    if not any(isinstance(handler, SafeStreamHandler) for handler in logger.handlers):
        handler = SafeStreamHandler(sys.stdout)
        handler.setFormatter(SafeJsonFormatter())
        logger.addHandler(handler)


def new_request_id(provided: str | None) -> str:
    """Use a safe request ID or create a new random identifier."""

    # Reject long or unsafe IDs to prevent forged log entries.
    if provided is not None and _REQUEST_ID_PATTERN.fullmatch(provided):
        return provided
    return uuid4().hex


def write_event(
    event: str,
    *,
    level: int = logging.INFO,
    **safe_fields: str | int | float | bool | None,
) -> None:
    """Send operational data through the allowlisted JSON formatter."""

    # Do not send missing values to the formatter.
    fields = {key: value for key, value in safe_fields.items() if value is not None}
    logging.getLogger("pulso").log(level, event, extra={"safe_fields": fields})
