"""Calculate price scenarios from stored costs, never from model guesses."""

from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from pulso.domain.exceptions import InvalidBusinessData
from pulso.infrastructure.database.management_repository import SqlManagementRepository

MONEY = Decimal("0.01")


def price_scenarios(
    session: Session, business_id: UUID, product_id: UUID, target_margin: Decimal | None
) -> tuple[str, dict[str, object]]:
    """Explain suggested gross margins without assuming operating profit."""
    product = SqlManagementRepository(session).get_product(
        business_id=business_id, product_id=product_id
    )
    cost = None if product.recipe is None else product.recipe.unit_cost
    if cost is None or cost <= 0:
        raise InvalidBusinessData(
            "Necesito una receta completa con precios vigentes y costo positivo."
        )
    margins = (
        [target_margin]
        if target_margin is not None
        else [Decimal("30"), Decimal("40"), Decimal("50")]
    )
    scenarios: list[dict[str, str]] = []
    for margin in margins:
        if not 0 <= margin < 100:
            raise InvalidBusinessData("El margen debe ser menor al 100% y no negativo.")
        price = (cost / (1 - margin / 100)).quantize(MONEY, rounding=ROUND_HALF_UP)
        profit = price - cost
        scenarios.append(
            {
                "gross_margin_percent": str((profit / price * 100).quantize(MONEY)),
                "sale_price": str(price),
                "gross_profit": str(profit),
                "markup_percent": str((profit / cost * 100).quantize(MONEY)),
            }
        )
    choices = "; ".join(
        f"Bs {row['sale_price']} (margen bruto {row['gross_margin_percent']}%, recargo {row['markup_percent']}%)"
        for row in scenarios
    )
    message = (
        f"Preparar {product.name} cuesta Bs {cost}. Escenarios: {choices}. "
        "El recargo se calcula sobre el costo; el margen, sobre el precio de venta. "
        "Todavía no descuentan alquiler, salarios ni otros gastos. Para evaluar rentabilidad neta "
        "necesito período y volumen de ventas. ¿Qué precio deseas elegir? No guardé ningún cambio."
    )
    return message, {"production_cost": str(cost), "scenarios": scenarios}
