"""Expose private files and real provider usage for the workspace."""

from datetime import datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from pulso.api.dependencies import CurrentUser, get_session
from pulso.domain.exceptions import InvalidBusinessData, RecordNotFound
from pulso.infrastructure.database.assistant_repository import SqlAssistantRepository
from pulso.infrastructure.database.models import (
    AiUsage,
    ChatMessage,
    MediaAsset,
    Product,
)
from pulso.infrastructure.database.private_media import visible_media
from pulso.infrastructure.database.repositories import SqlBusinessAccess
from pulso.infrastructure.database.usage_summary import usage_groups

router = APIRouter(prefix="/businesses/{business_id}")
DatabaseSession = Annotated[Session, Depends(get_session)]


class FileInfo(BaseModel):
    """Return safe metadata without a private filesystem path."""

    id: UUID
    name: str
    content_type: str
    size_bytes: int | None
    created_at: datetime
    thread_id: UUID | None
    conversation_title: str | None


class UsageInfo(BaseModel):
    """Return provider counters without private messages."""

    id: UUID
    created_at: datetime
    model_id: str
    status: str
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None


class UsageGroup(BaseModel):
    label: str
    requests: int


class UsageSummary(BaseModel):
    """Describe recorded usage, not an invented remaining quota."""

    model_id: str
    provider: str
    requests: int
    measured_requests: int
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    estimated_cost: None = None
    successful_requests: int
    failed_requests: int
    interrupted_requests: int
    requests_by_date: list[UsageGroup]
    requests_by_model: list[UsageGroup]
    local_requests_last_minute: int
    local_input_tokens_last_minute: int | None
    quota_remaining: None = None
    provider_rpm: None = None
    provider_tpm: None = None
    provider_rpd: None = None
    rate_limits_url: str = (
        "https://aistudio.google.com/rate-limit?timeRange=last-28-days"
    )
    latest_status: str | None
    entries: list[UsageInfo]


def _file(
    session: Session, business_id: UUID, user_id: UUID, file_id: UUID
) -> MediaAsset:
    """Limit conversation files to their uploader and legacy catalog files to their business."""

    asset = session.scalar(
        select(MediaAsset).where(
            MediaAsset.id == file_id,
            MediaAsset.business_id == business_id,
            MediaAsset.is_deleted.is_(False),
            visible_media(user_id, business_id),
        )
    )
    if asset is None:
        raise RecordNotFound("Archivo no encontrado o eliminado")
    return asset


def _path(request: Request, asset: MediaAsset) -> Path:
    """Resolve only generated storage keys inside the private media folder."""

    root = Path(request.app.state.settings.media_storage_path).resolve()
    path = (root / asset.storage_key).resolve()
    if not path.is_relative_to(root):
        raise RecordNotFound("Archivo no encontrado")
    return path


@router.get("/files", response_model=list[FileInfo])
def list_files(
    business_id: UUID, user: CurrentUser, session: DatabaseSession
) -> list[FileInfo]:
    """List persisted private attachments and product photos."""

    SqlBusinessAccess(session).require_reader(user_id=user.id, business_id=business_id)
    rows = session.scalars(
        select(MediaAsset)
        .where(
            MediaAsset.business_id == business_id,
            MediaAsset.is_deleted.is_(False),
            visible_media(user.id, business_id),
        )
        .order_by(MediaAsset.created_at.desc())
    )
    output = []
    for asset in rows:
        title = None
        if asset.thread_id is not None and asset.uploaded_by == user.id:
            title = session.scalar(
                select(ChatMessage.text)
                .where(
                    ChatMessage.business_id == business_id,
                    ChatMessage.thread_id == asset.thread_id,
                    ChatMessage.role == "user",
                )
                .order_by(ChatMessage.created_at)
                .limit(1)
            )
        output.append(
            FileInfo(
                id=asset.id,
                name=asset.original_name or "Archivo anterior",
                content_type=asset.type,
                size_bytes=asset.size_bytes,
                created_at=asset.created_at,
                thread_id=asset.thread_id if asset.uploaded_by == user.id else None,
                conversation_title=None if title is None else title[:100],
            )
        )
    return output


@router.get("/files/{file_id}/content")
def file_content(
    business_id: UUID,
    file_id: UUID,
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
) -> Response:
    """Send authorized bytes without a permanent public URL."""

    SqlBusinessAccess(session).require_reader(user_id=user.id, business_id=business_id)
    asset = _file(session, business_id, user.id, file_id)
    path = _path(request, asset)
    if not path.is_file():
        raise RecordNotFound("El archivo ya no está disponible")
    return Response(
        path.read_bytes(),
        media_type=asset.type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/files/{file_id}", status_code=204)
def delete_file(
    business_id: UUID,
    file_id: UUID,
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
) -> Response:
    """Delete only a file, leaving financial records and messages in place."""

    SqlBusinessAccess(session).require_editor(user_id=user.id, business_id=business_id)
    asset = _file(session, business_id, user.id, file_id)
    try:
        _path(request, asset).unlink(missing_ok=True)
    except OSError as error:
        raise InvalidBusinessData(
            "No se pudo eliminar el archivo. Intenta nuevamente"
        ) from error
    asset.is_deleted = True
    session.execute(
        update(Product)
        .where(Product.business_id == business_id, Product.photo_id == asset.id)
        .values(photo_id=None)
    )
    session.flush()
    return Response(status_code=204)


@router.get("/ai-usage", response_model=UsageSummary)
def ai_usage(
    business_id: UUID, request: Request, user: CurrentUser, session: DatabaseSession
) -> UsageSummary:
    """Show recorded usage without guessing availability, prices, or quota."""

    SqlBusinessAccess(session).require_reader(user_id=user.id, business_id=business_id)
    totals = session.execute(
        select(
            func.count(AiUsage.id),
            func.count(AiUsage.input_tokens),
            func.sum(AiUsage.input_tokens),
            func.sum(AiUsage.output_tokens),
            func.sum(AiUsage.total_tokens),
        ).where(AiUsage.business_id == business_id)
    ).one()
    rows = list(
        session.scalars(
            select(AiUsage)
            .where(AiUsage.business_id == business_id)
            .order_by(AiUsage.created_at.desc())
            .limit(50)
        )
    )
    settings = SqlAssistantRepository(session).active_settings(business_id=business_id)
    summary = dict(
        model_id=(
            request.app.state.settings.ai_model_id
            if settings is None
            else settings.model_id
        ),
        provider=request.app.state.settings.ai_provider,
        requests=totals[0],
        measured_requests=totals[1],
        input_tokens=totals[2],
        output_tokens=totals[3],
        total_tokens=totals[4],
        latest_status=None if not rows else rows[0].status,
        entries=[
            UsageInfo(
                id=row.id,
                created_at=row.created_at,
                model_id=row.model_id,
                status=row.status,
                input_tokens=row.input_tokens,
                output_tokens=row.output_tokens,
                total_tokens=row.total_tokens,
            )
            for row in rows
        ],
    )
    return UsageSummary.model_validate(
        {**summary, **usage_groups(session, business_id)}
    )
