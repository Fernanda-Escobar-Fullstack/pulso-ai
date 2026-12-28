"""Bind manual writes to a reviewed request and one database transaction."""

import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from pulso.api.dependencies import CurrentUser, get_session
from pulso.domain.exceptions import InvalidBusinessData, ResourceConflict
from pulso.infrastructure.database.models import PendingAction
from pulso.infrastructure.database.repositories import SqlBusinessAccess

DatabaseSession = Annotated[Session, Depends(get_session)]
router = APIRouter(prefix="/businesses/{business_id}/manual-actions")


def needs_confirmation(method: str, path: str) -> bool:
    return (
        method in {"POST", "PATCH", "PUT", "DELETE"}
        and bool(
            re.fullmatch(
                r"/businesses/[^/]+/(ingredients(?:/[^/]+(?:/prices)?)?|ingredient-registrations|purchases(?:/[^/]+)?|expenses(?:/[^/]+)?|products(?:/[^/]+(?:/recipes(?:/[^/]+)?)?)?|sales(?:/[^/]+)?)",
                path,
            )
        )
        and not path.endswith("/sales/quote")
    )


def request_digest(method: str, path: str, payload: object) -> str:
    value = json.dumps(
        [method, path, payload],
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(value.encode()).hexdigest()


class ManualPreviewRequest(BaseModel):
    method: str = Field(pattern="^(POST|PATCH|PUT|DELETE)$")
    path: str = Field(max_length=300)
    payload: dict[str, object] = Field(default_factory=dict)


class ManualPreviewResponse(BaseModel):
    confirmation_id: UUID
    expires_at: datetime


@router.post("/preview", response_model=ManualPreviewResponse)
def preview(
    business_id: UUID,
    payload: ManualPreviewRequest,
    user: CurrentUser,
    session: DatabaseSession,
) -> ManualPreviewResponse:
    """Prepare a receipt without executing or authorizing arbitrary routes."""
    SqlBusinessAccess(session).require_editor(user_id=user.id, business_id=business_id)
    if not payload.path.startswith(
        f"/businesses/{business_id}/"
    ) or not needs_confirmation(payload.method, payload.path):
        raise InvalidBusinessData("La operación manual no está permitida.")
    encoded = json.dumps(payload.payload, ensure_ascii=False)
    if len(encoded.encode()) > 100_000:
        raise InvalidBusinessData("La vista previa es demasiado grande.")
    action = PendingAction(
        business_id=business_id,
        actor_id=user.id,
        action_type="manual_request",
        preview={
            "digest": request_digest(payload.method, payload.path, payload.payload)
        },
        status="pending",
        idempotency_key=uuid4().hex,
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )
    session.add(action)
    session.flush()
    return ManualPreviewResponse(
        confirmation_id=action.id, expires_at=action.expires_at
    )


async def require_manual_confirmation(
    request: Request, user: CurrentUser, session: DatabaseSession, business_id: UUID
) -> None:
    """Lock and consume the receipt in the same transaction as the business write."""
    path = request.url.path.removeprefix("/api/v1")
    if not needs_confirmation(request.method, path):
        return
    SqlBusinessAccess(session).require_editor(user_id=user.id, business_id=business_id)
    try:
        action_id = UUID(request.headers.get("X-Pulso-Confirmation", ""))
    except ValueError:
        raise InvalidBusinessData(
            "Revisa y confirma los datos antes de guardarlos."
        ) from None
    action = session.scalar(
        select(PendingAction)
        .where(
            PendingAction.id == action_id,
            PendingAction.business_id == business_id,
            PendingAction.actor_id == user.id,
            PendingAction.action_type == "manual_request",
        )
        .with_for_update()
    )
    if action is None:
        raise InvalidBusinessData(
            "La confirmación no corresponde a esta cuenta o negocio."
        )
    if action.status == "confirmed":
        raise ResourceConflict(
            "Esta operación ya se guardó. Revisa los registros; no se duplicó."
        )
    expires = (
        action.expires_at.replace(tzinfo=UTC)
        if action.expires_at.tzinfo is None
        else action.expires_at
    )
    if action.status != "pending" or expires <= datetime.now(UTC):
        raise ResourceConflict("La confirmación expiró. Revisa nuevamente los datos.")
    body = await request.body()
    payload = json.loads(body) if body else {}
    if action.preview.get("digest") != request_digest(request.method, path, payload):
        raise InvalidBusinessData("Los datos cambiaron después de la revisión.")
    # A failed handler rolls this change back with the business records.
    action.status = "confirmed"
    session.flush()
