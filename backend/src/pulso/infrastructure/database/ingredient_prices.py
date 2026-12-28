"""Read actual recorded prices and keep historical labels stable."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from pulso.domain.units import convert_quantity
from pulso.infrastructure.database.models import Ingredient, Purchase, PurchaseLine


def current_price(
    session: Session,
    business_id: UUID,
    ingredient: Ingredient,
    as_of: datetime | None = None,
) -> Decimal | None:
    """Normalize only a recorded price that is effective by the selected time."""
    row = session.execute(
        select(PurchaseLine.quantity, PurchaseLine.unit, PurchaseLine.total_price)
        .join(Purchase, Purchase.id == PurchaseLine.purchase_id)
        .where(
            PurchaseLine.business_id == business_id,
            Purchase.business_id == business_id,
            PurchaseLine.ingredient_id == ingredient.id,
            Purchase.purchased_at <= (as_of or datetime.now(UTC)),
        )
        .order_by(
            Purchase.purchased_at.desc(), Purchase.created_at.desc(), Purchase.id.desc()
        )
        .limit(1)
    ).first()
    if row is None:
        return None
    normalized = convert_quantity(row.quantity, row.unit, ingredient.base_unit)
    return Decimal(str(row.total_price)) / normalized
