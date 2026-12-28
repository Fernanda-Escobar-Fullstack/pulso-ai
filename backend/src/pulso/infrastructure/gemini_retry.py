"""Read only documented retry timing, without exposing provider error bodies."""

import math
import re

from google.genai import errors

from pulso.domain.exceptions import ModelRateLimitExceeded


def rate_limit_error(error: errors.APIError) -> ModelRateLimitExceeded:
    """Keep RetryInfo when Google supplies it; never guess a reset time."""
    seconds = None
    body: object = error.details
    if isinstance(body, dict):
        nested = body.get("error", body)
        details = nested.get("details", []) if isinstance(nested, dict) else []
        if isinstance(details, list):
            for detail in details:
                if (
                    isinstance(detail, dict)
                    and detail.get("@type")
                    == "type.googleapis.com/google.rpc.RetryInfo"
                ):
                    delay = detail.get("retryDelay")
                    if isinstance(delay, str) and re.fullmatch(
                        r"[0-9]+(?:\.[0-9]+)?s", delay
                    ):
                        seconds = math.ceil(float(delay[:-1]))
    message = "Gemini limitó temporalmente las solicitudes."
    if seconds is not None:
        message += f" El proveedor indica reintentar en {seconds} segundos."
    return ModelRateLimitExceeded(message, retry_after_seconds=seconds)
