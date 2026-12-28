"""Expose account registration and session endpoints."""

from dataclasses import replace
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from pulso.api.dependencies import (
    AccessToken,
    AuthServiceDependency,
    CurrentUser,
    get_session,
)
from pulso.api.schemas import (
    ErrorResponse,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from pulso.infrastructure.database.models import User

router = APIRouter(
    prefix="/auth",
    responses={
        401: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register an account",
)
def register(
    payload: RegisterRequest,
    service: AuthServiceDependency,
    session: Annotated[Session, Depends(get_session)],
) -> UserResponse:
    """Create an account and return its public details."""

    user = service.register(
        email=str(payload.email),
        password=payload.password.get_secret_value(),
    )
    if payload.display_name:
        account = session.get(User, user.id)
        if account is not None:
            account.display_name = payload.display_name.strip()
            session.flush()
            user = replace(user, display_name=account.display_name)
    return UserResponse.from_record(user)


@router.post("/login", response_model=TokenResponse, summary="Start an access session")
def login(payload: LoginRequest, service: AuthServiceDependency) -> TokenResponse:
    """Check account credentials and return a bearer token."""

    token = service.login(
        email=str(payload.email),
        password=payload.password.get_secret_value(),
    )
    return TokenResponse.from_record(token)


@router.get("/me", response_model=UserResponse, summary="Get the current account")
def get_me(user: CurrentUser) -> UserResponse:
    """Return the account linked to the active access token."""

    return UserResponse.from_record(user)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Revoke the current access session",
)
def logout(
    token: AccessToken,
    user: CurrentUser,
    service: AuthServiceDependency,
) -> Response:
    """Revoke the current token so it cannot be reused."""

    # Resolve the user before revoking the token.
    _ = user
    service.logout(token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
