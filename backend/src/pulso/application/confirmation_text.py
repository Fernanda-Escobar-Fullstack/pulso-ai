"""Describe the exact validated operation that still needs human confirmation."""

import json
from datetime import datetime
from decimal import Decimal

MONTHS = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def confirmation_text(action: str, preview: dict[str, object], context: str) -> str:
    if action == "record_ingredient_price":
        return price_change_text(preview, context)
    if action not in {"create_sale", "create_purchase"}:
        return "He preparado una vista previa. Revísala antes de confirmar."
    sale = action == "create_sale"
    day = datetime.fromisoformat(
        str(preview["sold_at" if sale else "purchased_at"]).replace("Z", "+00:00")
    ).date()
    heading = "estas ventas" if sale else "esta compra"
    lines = [
        f"¿Deseas registrar {heading} del {day.day} de {MONTHS[day.month - 1]} de {day.year}?"
    ]
    data = json.loads(context)
    rows = (
        data.get("products" if sale else "ingredients", [])
        if isinstance(data, dict)
        else []
    )
    names = {str(r.get("id")): str(r.get("name")) for r in rows if isinstance(r, dict)}
    total = Decimal("0")
    items = preview.get("items", [])
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        identifier = str(item.get("product_id" if sale else "ingredient_id"))
        name = names.get(
            identifier, str(item.get("ingredient_name", "Producto seleccionado"))
        )
        quantity = Decimal(str(item["units" if sale else "quantity"]))
        amount = (
            quantity * Decimal(str(item["unit_price"]))
            if sale
            else Decimal(str(item["total_price"]))
        )
        total += amount
        unit = (
            ("unidad" if quantity == 1 else "unidades")
            if sale
            else str(item.get("unit", ""))
        )
        detail = (
            f"Bs {Decimal(str(item['unit_price'])):.2f} por unidad"
            if sale
            else f"Bs {amount:.2f} en total"
        )
        lines.append(f"• {name}: {quantity:g} {unit}, {detail}.")
    lines.append(f"Total: Bs {total:.2f}. Confirma abajo para guardarlo.")
    return "\n".join(lines)


def price_change_text(preview: dict[str, object], context: str) -> str:
    """Preview recipe cost effects with recorded costs, without writing a price."""
    from pulso.domain.units import convert_quantity

    data = json.loads(context)
    ingredients = data.get("ingredients", [])
    ingredient = next(
        (
            row
            for row in ingredients
            if str(row.get("id")) == str(preview["ingredient_id"])
        ),
        None,
    )
    if ingredient is None:
        return "Revisa el nuevo precio antes de confirmar."
    base = str(ingredient["unit"])
    proposed = Decimal(str(preview["total_price"])) / convert_quantity(
        Decimal(str(preview["quantity"])), str(preview["unit"]), base
    )
    lines = [
        f"¿Deseas cambiar el precio de {ingredient['name']} a Bs {proposed:.2f} por {base}?",
        "Aviso: cambiaría el costo de estos productos; sus precios de venta se mantienen:",
    ]
    affected = 0
    for product in data.get("products", []):
        recipe = product.get("recipe")
        if not recipe or not any(
            item.get("ingredient") == ingredient["name"] for item in recipe["items"]
        ):
            continue
        affected += 1
        if recipe.get("unit_cost") is None or any(
            item.get("cost") is None for item in recipe["items"]
        ):
            lines.append(
                f"• {product['name']}: costo incompleto; faltan precios registrados."
            )
            continue
        total = sum(
            (
                (
                    proposed
                    * convert_quantity(
                        Decimal(str(item["quantity"])), str(item["unit"]), base
                    )
                    if item.get("ingredient") == ingredient["name"]
                    else Decimal(str(item["cost"]))
                )
                for item in recipe["items"]
            ),
            Decimal("0"),
        )
        new = (total / Decimal(str(recipe["yield_units"]))).quantize(Decimal("0.01"))
        lines.append(
            f"• {product['name']}: Bs {Decimal(str(recipe['unit_cost'])):.2f} → Bs {new:.2f} por unidad."
        )
    if not affected:
        lines[-1] = "Este insumo no aparece en las recetas actuales."
    lines.append("El precio actual se conserva hasta que confirmes.")
    return "\n".join(lines)
