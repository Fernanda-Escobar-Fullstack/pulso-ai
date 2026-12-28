"""Provide shared database, authentication, and business dependencies."""

from collections.abc import Generator
from typing import Annotated, cast

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker

from pulso.application.assistant_actions import AssistantActions
from pulso.application.assistant_guardrails import AssistantGuardrails
from pulso.application.assistant_models import AssistantSettingsData
from pulso.application.assistant_service import (
    AssistantAdminService,
    AssistantHistoryService,
    AssistantModelGateway,
    AssistantRequestLimiter,
    AssistantService,
)
from pulso.application.assistant_tools import AssistantToolRegistry
from pulso.application.auth_service import AuthService
from pulso.application.business_service import BusinessService
from pulso.application.expense_service import ExpenseService
from pulso.application.ingredient_service import IngredientService
from pulso.application.management_service import ManagementService
from pulso.domain.records import UserData
from pulso.infrastructure.database.assistant_repository import SqlAssistantRepository
from pulso.infrastructure.database.auth_repository import SqlAuthRepository
from pulso.infrastructure.database.business_repository import SqlBusinessRepository
from pulso.infrastructure.database.management_repository import SqlManagementRepository
from pulso.infrastructure.database.repositories import (
    SqlBusinessAccess,
    SqlExpenseRepository,
    SqlIngredientRepository,
)
from pulso.infrastructure.gemini_gateway import GeminiAssistantGateway
from pulso.infrastructure.media_storage import LocalMediaStorage
from pulso.infrastructure.rate_limit import InMemoryAssistantRateLimiter
from pulso.infrastructure.security import OpaqueSessionTokenIssuer, ScryptPasswordHasher

bearer_scheme = HTTPBearer(auto_error=False)


def get_session(request: Request) -> Generator[Session, None, None]:
    """Open one database session and manage its transaction."""

    # Return a clear service error when the database is not configured.
    factory = cast(
        sessionmaker[Session] | None,
        getattr(request.app.state, "session_factory", None),
    )
    if factory is None:
        raise HTTPException(status_code=503, detail="The database is not configured")

    # Commit successful requests and roll back failed requests.
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_auth_service(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> AuthService:
    """Build the account service with database and security adapters."""

    settings = request.app.state.settings
    return AuthService(
        accounts=SqlAuthRepository(session),
        passwords=ScryptPasswordHasher(),
        tokens=OpaqueSessionTokenIssuer(settings.access_token_ttl_minutes),
    )


def get_access_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> str:
    """Read the bearer token or reject an unauthenticated request."""

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Authentication is required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credentials.credentials


def get_current_user(
    token: Annotated[str, Depends(get_access_token)],
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> UserData:
    """Resolve the account linked to the active bearer token."""

    return service.authenticate(token)


def get_business_service(
    session: Annotated[Session, Depends(get_session)],
) -> BusinessService:
    """Build business services with scoped database access."""

    return BusinessService(
        access=SqlBusinessAccess(session),
        businesses=SqlBusinessRepository(session),
    )


def get_ingredient_service(
    session: Annotated[Session, Depends(get_session)],
) -> IngredientService:
    """Build ingredient services for the current request."""

    return IngredientService(
        access=SqlBusinessAccess(session),
        ingredients=SqlIngredientRepository(session),
    )


def get_expense_service(
    session: Annotated[Session, Depends(get_session)],
) -> ExpenseService:
    """Build expense services for the current request."""

    return ExpenseService(
        access=SqlBusinessAccess(session),
        expenses=SqlExpenseRepository(session),
    )


def get_management_service(
    session: Annotated[Session, Depends(get_session)],
) -> ManagementService:
    """Build manual management services for one request."""

    return ManagementService(
        access=SqlBusinessAccess(session),
        repository=SqlManagementRepository(session),
    )


def _default_assistant_settings(request: Request) -> AssistantSettingsData:
    """Build the initial assistant settings from validated configuration."""

    settings = request.app.state.settings
    return AssistantSettingsData(
        prompt_version="prompt-1",
        model_id=settings.ai_model_id,
        system_prompt="Use clear, short answers and ask for missing business data.",
        temperature=settings.ai_temperature,
        max_output_tokens=settings.ai_max_output_tokens,
    )


def get_assistant_gateway(request: Request) -> AssistantModelGateway:
    """Return an injected test gateway or the configured Gemini adapter."""

    injected = getattr(request.app.state, "assistant_gateway", None)
    if injected is not None:
        return cast(AssistantModelGateway, injected)
    settings = request.app.state.settings
    if settings.ai_provider != "gemini":
        raise HTTPException(
            status_code=503, detail="The selected AI provider is not configured"
        )
    if (
        settings.gemini_api_key is None
        or not settings.gemini_api_key.get_secret_value().strip()
    ):
        raise HTTPException(status_code=503, detail="Gemini is not configured")
    gateway = GeminiAssistantGateway(settings.gemini_api_key.get_secret_value())
    request.app.state.assistant_gateway = gateway
    return gateway


def get_assistant_rate_limiter(request: Request) -> AssistantRequestLimiter:
    """Return one process-wide assistant request limiter."""

    injected = getattr(request.app.state, "assistant_rate_limiter", None)
    if injected is not None:
        return cast(AssistantRequestLimiter, injected)
    settings = request.app.state.settings
    limiter = InMemoryAssistantRateLimiter(
        request_limit=settings.assistant_requests_per_minute,
        window_seconds=60,
    )
    request.app.state.assistant_rate_limiter = limiter
    return limiter


def get_assistant_service(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    gateway: Annotated[AssistantModelGateway, Depends(get_assistant_gateway)],
    rate_limiter: Annotated[
        AssistantRequestLimiter, Depends(get_assistant_rate_limiter)
    ],
) -> AssistantService:
    """Build the complete assistant harness for one request."""

    settings = request.app.state.settings
    return AssistantService(
        access=SqlBusinessAccess(session),
        repository=SqlAssistantRepository(session),
        gateway=gateway,
        tools=AssistantToolRegistry(),
        guardrails=AssistantGuardrails(),
        media_storage=LocalMediaStorage(settings.media_storage_path),
        rate_limiter=rate_limiter,
        default_settings=_default_assistant_settings(request),
        context_message_limit=settings.ai_context_messages,
    )


def get_assistant_actions(
    session: Annotated[Session, Depends(get_session)],
) -> AssistantActions:
    """Build safe writes independently of Gemini availability."""
    return AssistantActions(
        access=SqlBusinessAccess(session),
        repository=SqlAssistantRepository(session),
        tools=AssistantToolRegistry(),
    )


def get_assistant_history_service(
    session: Annotated[Session, Depends(get_session)],
) -> AssistantHistoryService:
    """Build conversation history without loading the AI provider."""

    return AssistantHistoryService(
        access=SqlBusinessAccess(session),
        repository=SqlAssistantRepository(session),
    )


def get_assistant_admin_service(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> AssistantAdminService:
    """Build protected settings management for one request."""

    return AssistantAdminService(
        access=SqlBusinessAccess(session),
        repository=SqlAssistantRepository(session),
        guardrails=AssistantGuardrails(),
        default_settings=_default_assistant_settings(request),
    )


CurrentUser = Annotated[UserData, Depends(get_current_user)]
AuthServiceDependency = Annotated[AuthService, Depends(get_auth_service)]
BusinessServiceDependency = Annotated[BusinessService, Depends(get_business_service)]
IngredientServiceDependency = Annotated[
    IngredientService, Depends(get_ingredient_service)
]
ExpenseServiceDependency = Annotated[ExpenseService, Depends(get_expense_service)]
ManagementServiceDependency = Annotated[
    ManagementService, Depends(get_management_service)
]
AssistantServiceDependency = Annotated[AssistantService, Depends(get_assistant_service)]
AssistantHistoryServiceDependency = Annotated[
    AssistantHistoryService,
    Depends(get_assistant_history_service),
]
AssistantAdminServiceDependency = Annotated[
    AssistantAdminService, Depends(get_assistant_admin_service)
]
AccessToken = Annotated[str, Depends(get_access_token)]

AssistantActionsDependency = Annotated[AssistantActions, Depends(get_assistant_actions)]
