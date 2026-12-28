"""Normalize observed image/audio fields without deriving facts from proposed actions."""

import json

from pulso.application.assistant_guardrails import AssistantGuardrails

ALIASES = {
    "fecha": "date",
    "productName": "product",
    "productname": "product",
    "unitprice": "unit_price",
    "productid": "product_id",
    "soldat": "date",
    "sale_date": "date",
    "purchase_date": "date",
    "sold_at": "date",
    "fecha_venta": "date",
    "fecha_compra": "date",
    "fecha_de_venta": "date",
    "product_name": "product",
    "nombre_producto": "product",
    "producto": "product",
    "ingredient_name": "ingredient",
    "insumo": "ingredient",
    "ingrediente": "ingredient",
    "cantidad": "quantity",
    "qty": "quantity",
    "unidades": "units",
    "unidad": "unit",
    "precio_unitario": "unit_price",
    "precio_por_unidad": "unit_price",
    "subtotal": "total_price",
    "importe": "total_price",
    "precio_total": "total_price",
    "productos": "items",
    "detalle": "items",
    "lines": "items",
    "line_items": "items",
}


def normalize_fields(value: object) -> object:
    """Retain recognized factual aliases so later clarification keeps its evidence."""
    if isinstance(value, dict):
        return {
            ALIASES.get(
                AssistantGuardrails.normalize(str(k)).replace(" ", "_"), str(k)
            ): normalize_fields(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [normalize_fields(v) for v in value[:100]]
    return value


def attachment_text(data: dict[str, object], context: str = "{}") -> str:
    """Render observed units, prices, dates and scoped product identities as evidence."""
    normalized = normalize_fields(data)
    catalog = json.loads(context)
    rows = (
        [*catalog.get("products", []), *catalog.get("ingredients", [])]
        if isinstance(catalog, dict)
        else []
    )
    names = {
        str(row.get("id")): str(row.get("name", ""))
        for row in rows
        if isinstance(row, dict)
    }
    parts = [json.dumps(normalized, ensure_ascii=False)]

    def collect(row: object) -> None:
        if isinstance(row, dict):
            if row.get("units") is not None:
                parts.append(f"{row['units']} unidades")
            elif row.get("quantity") is not None and row.get("unit"):
                parts.append(f"{row['quantity']} {row['unit']}")
            elif row.get("quantity") is not None and (
                row.get("product") or row.get("product_id")
            ):
                parts.append(f"{row['quantity']} unidades")
            for key in ("unit_price", "price", "total_price"):
                if row.get(key) is not None:
                    parts.append(f"Bs {row[key]}")
            for key in ("product_id", "ingredient_id"):
                if str(row.get(key)) in names:
                    parts.append(names[str(row[key])])
            for item in row.values():
                collect(item)
        elif isinstance(row, list):
            for item in row:
                collect(item)

    collect(normalized)
    return " ".join(parts)
