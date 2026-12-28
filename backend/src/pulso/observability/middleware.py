"""Record safe HTTP timing information and connect related requests."""

import logging
from time import perf_counter

from fastapi import Request
from fastapi.routing import APIRoute
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import JSONResponse, Response

from pulso.observability.logging import new_request_id, write_event


def _route_name(request: Request) -> str:
    """Use the matched route template instead of private URL values."""

    # Unknown paths are not safe to copy into a log entry.
    route = request.scope.get("route")
    if isinstance(route, APIRoute):
        return route.path
    return "unmatched"


async def observe_http_request(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    """Log each request using its timing, route, and generated request ID."""

    # Only allow safe characters in client-provided correlation IDs.
    request_id = new_request_id(request.headers.get("X-Request-ID"))
    request.state.request_id = request_id
    started = perf_counter()
    status_code = 500
    error_type: str | None = None
    try:
        response = await call_next(request)
        status_code = response.status_code
    except Exception as error:
        # Never expose internal error text or stack traces to the client.
        error_type = type(error).__name__
        response = JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_server_error",
                    "message": "An unexpected error occurred",
                }
            },
        )
    response.headers["X-Request-ID"] = request_id

    # Store only the method, route template, status, time, and error type.
    write_event(
        "http_request_completed",
        level=logging.ERROR if status_code >= 500 else logging.INFO,
        request_id=request_id,
        method=request.method,
        route=_route_name(request),
        status_code=status_code,
        duration_ms=round((perf_counter() - started) * 1000, 2),
        error_type=error_type,
    )
    return response
