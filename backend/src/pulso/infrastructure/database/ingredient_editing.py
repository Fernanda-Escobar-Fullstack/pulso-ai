"""Edit current ingredient facts without replacing purchase or sale history."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from pulso.domain.exceptions import InvalidBusinessData, RecordNotFound
from pulso.domain.units import UNIT_GROUPS, normalize_unit
from pulso.infrastructure.database.ingredient_lifecycle import check_new_name
from pulso.infrastructure.database.models import (
    Ingredient,
    Purchase,
    PurchaseLine,
    RecipeItem,
)


def edit_ingredient(
    session: Session,
    business_id: UUID,
    ingredient_id: UUID,
    name: str,
    base_unit: str | None,
    unit_price: Decimal | None,
) -> Ingredient:
    """Append a price reference and retain the ingredient identity used by recipes."""
    check_new_name(session, business_id, name, exclude_id=ingredient_id)
    ingredient = session.scalar(
        select(Ingredient)
        .where(
            Ingredient.business_id == business_id,
            Ingredient.id == ingredient_id,
            Ingredient.is_active.is_(True),
        )
        .with_for_update()
    )
    if ingredient is None:
        raise RecordNotFound("Insumo no encontrado")
    unit = normalize_unit(base_unit or ingredient.base_unit)
    used = session.scalar(
        select(PurchaseLine.id)
        .where(
            PurchaseLine.business_id == business_id,
            PurchaseLine.ingredient_id == ingredient.id,
        )
        .limit(1)
    ) or session.scalar(
        select(RecipeItem.id)
        .where(
            RecipeItem.business_id == business_id,
            RecipeItem.ingredient_id == ingredient.id,
        )
        .limit(1)
    )
    if used and UNIT_GROUPS[unit] != UNIT_GROUPS[normalize_unit(ingredient.base_unit)]:
        raise InvalidBusinessData(
            "No puedo convertir masa, volumen y unidades sin una equivalencia. Conserva una unidad compatible."
        )
    freeze_labels(session, ingredient)
    ingredient.name = name.strip()
    ingredient.base_unit = unit
    if unit_price is not None:
        append_unit_price(session, ingredient, unit_price)
    session.flush()
    return ingredient


def freeze_labels(session: Session, ingredient: Ingredient) -> None:
    """Fill legacy labels before a rename, without changing numeric records."""
    session.execute(
        update(PurchaseLine)
        .where(
            PurchaseLine.business_id == ingredient.business_id,
            PurchaseLine.ingredient_id == ingredient.id,
            PurchaseLine.ingredient_name_snapshot.is_(None),
        )
        .values(ingredient_name_snapshot=ingredient.name)
    )
    session.execute(
        update(PurchaseLine)
        .where(
            PurchaseLine.business_id == ingredient.business_id,
            PurchaseLine.ingredient_id == ingredient.id,
            PurchaseLine.base_unit_snapshot.is_(None),
        )
        .values(base_unit_snapshot=ingredient.base_unit)
    )
    session.execute(
        update(RecipeItem)
        .where(
            RecipeItem.business_id == ingredient.business_id,
            RecipeItem.ingredient_id == ingredient.id,
            RecipeItem.ingredient_name_snapshot.is_(None),
        )
        .values(ingredient_name_snapshot=ingredient.name)
    )


def append_unit_price(session: Session, ingredient: Ingredient, price: Decimal) -> None:
    """Store an exact equivalent quote, never a completed purchase."""
    if not price.is_finite() or price < 0:
        raise InvalidBusinessData("El precio debe ser un importe válido y no negativo.")
    factor = Decimal(10) ** max(0, -int(price.as_tuple().exponent) - 2)
    purchase = Purchase(
        business_id=ingredient.business_id,
        purchased_at=datetime.now(UTC),
        record_type="reference",
    )
    session.add(purchase)
    session.flush()
    session.add(
        PurchaseLine(
            business_id=ingredient.business_id,
            purchase_id=purchase.id,
            ingredient_id=ingredient.id,
            ingredient_name_snapshot=ingredient.name,
            base_unit_snapshot=ingredient.base_unit,
            quantity=factor,
            unit=ingredient.base_unit,
            total_price=(price * factor).quantize(Decimal("0.01")),
        )
    )
