"""Preserve recipe history while changing ingredient availability."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pulso.domain.exceptions import RecordNotFound, ResourceConflict
from pulso.infrastructure.database.models import (
    Business,
    Ingredient,
    Product,
    RecipeItem,
    RecipeVersion,
)


def ingredient_named(
    session: Session, business_id: UUID, name: str
) -> Ingredient | None:
    """Find an existing name, including archived ingredients."""
    return session.scalar(
        select(Ingredient).where(
            Ingredient.business_id == business_id,
            func.lower(Ingredient.name) == name.strip().lower(),
        )
    )


def check_new_name(
    session: Session, business_id: UUID, name: str, exclude_id: UUID | None = None
) -> None:
    """Do not replace history by creating another ingredient."""
    # Serialize catalog name changes even when the database collation is case-sensitive.
    session.scalar(
        select(Business.id).where(Business.id == business_id).with_for_update()
    )
    existing = ingredient_named(session, business_id, name)
    if existing is not None and existing.id != exclude_id:
        message = (
            "Este insumo está archivado. Puedes reactivarlo desde Insumos archivados."
            if not existing.is_active
            else "Ya existe un insumo con ese nombre."
        )
        raise ResourceConflict(message)


def lifecycle_preview(
    session: Session, business_id: UUID, ingredient_id: UUID, active: bool
) -> dict[str, object]:
    """Read affected products from their current recipe version."""
    ingredient = session.scalar(
        select(Ingredient).where(
            Ingredient.id == ingredient_id, Ingredient.business_id == business_id
        )
    )
    if ingredient is None:
        raise RecordNotFound("Insumo no encontrado")
    latest = (
        select(
            RecipeVersion.product_id,
            func.max(RecipeVersion.version_number).label("version"),
        )
        .where(RecipeVersion.business_id == business_id)
        .group_by(RecipeVersion.product_id)
        .subquery()
    )
    names = session.scalars(
        select(Product.name)
        .join(RecipeVersion, RecipeVersion.product_id == Product.id)
        .join(
            latest,
            (latest.c.product_id == Product.id)
            & (latest.c.version == RecipeVersion.version_number),
        )
        .join(RecipeItem, RecipeItem.recipe_version_id == RecipeVersion.id)
        .where(
            Product.business_id == business_id,
            Product.is_active.is_(True),
            RecipeItem.business_id == business_id,
            RecipeItem.ingredient_id == ingredient_id,
        )
        .distinct()
    )
    return {
        "ingredient_id": str(ingredient.id),
        "ingredient_name": ingredient.name,
        "is_active": active,
        "affected_products": sorted(names),
        "warning": "Se conservan compras, recetas y ventas históricas. El costo actual queda incompleto al desactivar.",
    }


def set_ingredient_active(
    session: Session, business_id: UUID, ingredient_id: UUID, active: bool
) -> dict[str, object]:
    """Apply only availability; never rewrite historical prices or sale costs."""
    preview = lifecycle_preview(session, business_id, ingredient_id, active)
    ingredient = session.scalar(
        select(Ingredient)
        .where(Ingredient.id == ingredient_id, Ingredient.business_id == business_id)
        .with_for_update()
    )
    if ingredient is None:
        raise RecordNotFound("Insumo no encontrado")
    ingredient.is_active = active
    session.flush()
    return preview
