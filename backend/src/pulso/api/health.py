"""Return basic information about the running API."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from pulso.api.dependencies import get_session
from pulso.api.schemas import ErrorResponse

router = APIRouter()


class HealthResponse(BaseModel):
    """Define the JSON returned by health endpoints."""

    status: Literal["ok"] = "ok"


@router.get("/health", response_model=HealthResponse, summary="API health")
def health_check() -> HealthResponse:
    """Return a successful response when the API can answer requests."""

    # This check confirms that the HTTP application is running.
    return HealthResponse()


@router.get(
    "/health/ready",
    response_model=HealthResponse,
    summary="Database readiness",
    responses={503: {"model": ErrorResponse}},
)
def readiness_check(
    session: Annotated[Session, Depends(get_session)],
) -> HealthResponse:
    """Check that the API can reach its configured database."""

    # A simple query confirms that the database accepts connections.
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=503, detail="The database is not ready"
        ) from error
    return HealthResponse()
