"""Share the access rule for private attachments and catalog photos."""

from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from pulso.domain.exceptions import InvalidBusinessData
from pulso.infrastructure.database.models import MediaAsset, Product


def visible_media(user_id: UUID, business_id: UUID) -> ColumnElement[bool]:
    """Allow own chat files and photos intentionally linked to this business catalog."""

    catalog_photo = (
        select(Product.id)
        .where(
            Product.business_id == business_id,
            Product.photo_id == MediaAsset.id,
        )
        .exists()
    )
    return or_(
        MediaAsset.uploaded_by == user_id, MediaAsset.thread_id.is_(None), catalog_photo
    )


def require_visible_photo(
    session: "Session", business_id: UUID, user_id: UUID, photo_id: UUID
) -> MediaAsset:
    """Require ownership or an intentionally shared catalog image before linking it."""
    asset = session.scalar(
        select(MediaAsset).where(
            MediaAsset.id == photo_id,
            MediaAsset.business_id == business_id,
            MediaAsset.is_deleted.is_(False),
            MediaAsset.type.in_(("image/png", "image/jpeg", "image/webp")),
            visible_media(user_id, business_id),
        )
    )
    if asset is None:
        raise InvalidBusinessData(
            "La imagen no está disponible para esta cuenta y negocio."
        )
    return asset
