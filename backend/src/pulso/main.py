"""Create the FastAPI application and connect its routes."""

from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from pulso.api.router import router as api_router
from pulso.core.config import Settings, get_settings
from pulso.domain.exceptions import (
    AssistantRateLimitExceeded,
    BusinessAccessDenied,
    EmailAlreadyRegistered,
    InvalidBusinessData,
    InvalidCredentials,
    MembershipAlreadyExists,
    ModelProviderUnavailable,
    ModelRateLimitExceeded,
    RecordNotFound,
    ResourceConflict,
)
from pulso.infrastructure.database.session import make_engine, make_session_factory
from pulso.observability.logging import configure_logging
from pulso.observability.middleware import observe_http_request


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, str]] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Build the same error structure for every API error."""

    # Keep optional validation details inside the error object.
    error: dict[str, object] = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return JSONResponse(
        status_code=status_code,
        content={"error": error},
        headers=headers,
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create the API with normal settings or test settings."""

    # Use the given settings for tests or read the normal settings.
    resolved_settings = settings if settings is not None else get_settings()

    # Configure JSON logs before starting any API operations.
    configure_logging(resolved_settings.log_level)

    # Create database connections only when a database URL is configured.
    engine: Engine | None = (
        make_engine(resolved_settings.database_url)
        if resolved_settings.database_url is not None
        else None
    )
    session_factory: sessionmaker[Session] | None = (
        make_session_factory(engine) if engine is not None else None
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        """Close the database engine when the application stops."""

        # Keep the engine open while the application accepts requests.
        yield
        if engine is not None:
            engine.dispose()

    # Create the HTTP application and its API information.
    app = FastAPI(
        title="Pulso API",
        version="0.2.0",
        description="Business management API with protected business resources.",
        lifespan=lifespan,
    )

    # Keep settings and database connections available to dependencies.
    app.state.settings = resolved_settings
    app.state.engine = engine
    app.state.session_factory = session_factory

    # Measure HTTP requests and add a safe correlation header.
    app.middleware("http")(observe_http_request)

    # Add the public API path to all registered endpoints.
    app.include_router(api_router, prefix="/api/v1")

    @app.exception_handler(InvalidCredentials)
    async def invalid_credentials_handler(
        request: Request, error: InvalidCredentials
    ) -> JSONResponse:
        """Return a safe authentication error."""

        return _error_response(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_credentials",
            message=str(error),
            headers={"WWW-Authenticate": "Bearer"},
        )

    @app.exception_handler(EmailAlreadyRegistered)
    async def duplicate_email_handler(
        request: Request, error: EmailAlreadyRegistered
    ) -> JSONResponse:
        """Return a conflict when an email is already registered."""

        return _error_response(
            status_code=status.HTTP_409_CONFLICT,
            code="email_already_registered",
            message=str(error),
        )

    @app.exception_handler(MembershipAlreadyExists)
    async def duplicate_membership_handler(
        request: Request, error: MembershipAlreadyExists
    ) -> JSONResponse:
        """Return a conflict when a membership already exists."""

        return _error_response(
            status_code=status.HTTP_409_CONFLICT,
            code="membership_already_exists",
            message=str(error),
        )

    @app.exception_handler(ResourceConflict)
    async def resource_conflict_handler(
        request: Request, error: ResourceConflict
    ) -> JSONResponse:
        """Return a conflict when a related record prevents a change."""

        return _error_response(
            status_code=status.HTTP_409_CONFLICT,
            code="resource_conflict",
            message=str(error),
        )

    @app.exception_handler(BusinessAccessDenied)
    async def business_access_handler(
        request: Request, error: BusinessAccessDenied
    ) -> JSONResponse:
        """Return a forbidden response without exposing business records."""

        return _error_response(
            status_code=status.HTTP_403_FORBIDDEN,
            code="business_access_denied",
            message=str(error),
        )

    @app.exception_handler(RecordNotFound)
    async def record_not_found_handler(
        request: Request, error: RecordNotFound
    ) -> JSONResponse:
        """Return the same not-found response for hidden business records."""

        return _error_response(
            status_code=status.HTTP_404_NOT_FOUND,
            code="not_found",
            message=str(error),
        )

    @app.exception_handler(InvalidBusinessData)
    async def invalid_business_data_handler(
        request: Request, error: InvalidBusinessData
    ) -> JSONResponse:
        """Return a validation response for invalid business data."""

        return _error_response(
            status_code=422,
            code="invalid_business_data",
            message=str(error),
        )

    @app.exception_handler(ModelRateLimitExceeded)
    async def model_rate_limit_handler(
        request: Request, error: ModelRateLimitExceeded
    ) -> JSONResponse:
        """Return a retryable response when the free provider quota is exhausted."""

        response = _error_response(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            code="model_rate_limit_exceeded",
            message=str(error),
        )
        if error.retry_after_seconds is not None:
            response.headers["Retry-After"] = str(error.retry_after_seconds)
        return response

    @app.exception_handler(AssistantRateLimitExceeded)
    async def assistant_rate_limit_handler(
        request: Request, error: AssistantRateLimitExceeded
    ) -> JSONResponse:
        """Return a retryable response when one account sends too many prompts."""

        return _error_response(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            code="assistant_rate_limit_exceeded",
            message=str(error),
            headers={"Retry-After": "60"},
        )

    @app.exception_handler(ModelProviderUnavailable)
    async def model_provider_handler(
        request: Request, error: ModelProviderUnavailable
    ) -> JSONResponse:
        """Return a safe gateway error when the model provider fails."""

        return _error_response(
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="model_provider_unavailable",
            message=str(error),
        )

    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        """Return safe field errors for invalid request bodies."""

        details = [
            {
                "field": ".".join(str(part) for part in item.get("loc", ())),
                "message": str(item.get("msg", "Invalid value")),
            }
            for item in error.errors()
        ]
        return _error_response(
            status_code=422,
            code="request_validation_error",
            message="The request contains invalid data",
            details=details,
        )

    @app.exception_handler(HTTPException)
    async def http_error_handler(
        request: Request, error: HTTPException
    ) -> JSONResponse:
        """Return framework errors in the same response structure."""

        message = (
            error.detail
            if isinstance(error.detail, str)
            else "The request could not be completed"
        )
        headers = error.headers
        if error.status_code == status.HTTP_401_UNAUTHORIZED and headers is None:
            headers = {"WWW-Authenticate": "Bearer"}
        return _error_response(
            status_code=error.status_code,
            code=f"http_{error.status_code}",
            message=message,
            headers=headers,
        )

    return app


# Uvicorn starts the application using this object.
app = create_app()
