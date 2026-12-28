"""Expose archived ingredients and confirmed availability changes."""

import hashlib
import json
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from pulso.api.assistant_schemas import PendingActionResponse
from pulso.api.dependencies import CurrentUser
from pulso.api.workspace import DatabaseSession
from pulso.infrastructure.database.assistant_repository import SqlAssistantRepository
from pulso.infrastructure.database.ingredient_lifecycle import lifecycle_preview
from pulso.infrastructure.database.models import Ingredient
from pulso.infrastructure.database.repositories import SqlBusinessAccess

router = APIRouter(prefix="/businesses/{business_id}/ingredient-lifecycle")


class LifecycleRequest(BaseModel):
    """Request a preview, never an immediate write."""

    ingredient_id: UUID
    is_active: bool


class ArchivedIngredient(BaseModel):
    """Show enough data to restore the original record."""

    id: UUID
    name: str
    base_unit: str


@router.get("/archived", response_model=list[ArchivedIngredient])
def archived(
    business_id: UUID, user: CurrentUser, session: DatabaseSession
) -> list[ArchivedIngredient]:
    SqlBusinessAccess(session).require_reader(user_id=user.id, business_id=business_id)
    rows = session.scalars(
        select(Ingredient)
        .where(Ingredient.business_id == business_id, Ingredient.is_active.is_(False))
        .order_by(Ingredient.name)
    )
    return [
        ArchivedIngredient(id=row.id, name=row.name, base_unit=row.base_unit)
        for row in rows
    ]


@router.post("/preview", response_model=PendingActionResponse)
def preview(
    business_id: UUID,
    payload: LifecycleRequest,
    user: CurrentUser,
    session: DatabaseSession,
) -> PendingActionResponse:
    SqlBusinessAccess(session).require_editor(user_id=user.id, business_id=business_id)
    values = lifecycle_preview(
        session, business_id, payload.ingredient_id, payload.is_active
    )
    digest = hashlib.sha256(
        f"{business_id}:{user.id}:lifecycle:{json.dumps(values, sort_keys=True)}".encode()
    ).hexdigest()
    action = SqlAssistantRepository(session).create_pending_action(
        business_id=business_id,
        actor_id=user.id,
        action_type="set_ingredient_active",
        preview=values,
        idempotency_key=digest,
    )
    return PendingActionResponse.from_record(action)
