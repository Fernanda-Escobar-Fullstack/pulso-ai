"""Check dated financial writes against facts supplied in the authorized task."""

import calendar
import re
from datetime import date

from pulso.application.assistant_guardrails import AssistantGuardrails
from pulso.application.transaction_context import (
    MONTHS,
    missing_context,
    validate_plan_date,
)
from pulso.domain.exceptions import InvalidBusinessData


def expense_period(text: str) -> tuple[date, date] | None:
    normalized = AssistantGuardrails.normalize(text)
    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", normalized)
    if len(dates) >= 2:
        try:
            return date.fromisoformat(dates[-2]), date.fromisoformat(dates[-1])
        except ValueError:
            return None
    match = re.search(r"\b(" + "|".join(MONTHS) + r") (?:de )?(\d{4})\b", normalized)
    if match:
        year, month = int(match[2]), MONTHS[match[1]]
        return date(year, month, 1), date(
            year, month, calendar.monthrange(year, month)[1]
        )
    return None


def questions_for_write(
    tool: str, arguments: dict[str, object], evidence: str, context: str
) -> list[str]:
    """Never accept a guessed date just because the model filled a required field."""
    if tool in {"create_purchase", "create_sale"}:
        kind = "sale" if tool == "create_sale" else "purchase"
        questions = missing_context(evidence, context, kind=kind)
        key = "sold_at" if kind == "sale" else "purchased_at"
        if not questions and not validate_plan_date(evidence, arguments.get(key)):
            questions = [
                "¿En qué fecha se realizó la operación? Necesito confirmar la fecha antes de registrarla."
            ]
        if not questions:
            questions = transaction_lines(arguments, evidence, context, kind)
        return questions
    if tool in {"create_ingredient_with_price", "record_ingredient_price"}:
        if not validate_plan_date(evidence, arguments.get("purchased_at")):
            return ["¿Desde qué fecha se aplica este precio?"]
    if tool == "create_expense":
        period = expense_period(evidence)
        if period is None:
            if (
                arguments.get("periodicity") == "one_time"
                and validate_plan_date(evidence, arguments.get("period_start"))
                and arguments.get("period_start") == arguments.get("period_end")
            ):
                return []
            return [
                "¿Qué período cubre este gasto? Indica el mes y año o las fechas de inicio y fin."
            ]
        if (
            str(arguments.get("period_start")),
            str(arguments.get("period_end")),
        ) != tuple(day.isoformat() for day in period):
            return [
                "Necesito confirmar las fechas del período antes de registrar el gasto."
            ]
    return []


def transaction_lines(
    arguments: dict[str, object], evidence: str, context: str, kind: str
) -> list[str]:
    """Check proposed records and quantities against supplied transaction evidence."""
    from decimal import Decimal, InvalidOperation

    from pulso.application.transaction_context import (
        NUMBER,
        NUMBERS,
        UNITS,
        matching_records,
    )
    from pulso.domain.units import convert_quantity, normalize_unit

    normalized = AssistantGuardrails.normalize(evidence)
    rows = matching_records(evidence, context, kind)
    allowed = {str(row.get("id")) for row in rows}
    measured = re.findall(rf"\b({NUMBER})\s*({UNITS})\b", normalized)
    counted = re.findall(
        rf"\b(?:compre|compramos|vendi|vendimos)\s+({NUMBER})\s+(?!bolivianos?\b|bs\b)",
        normalized,
    )
    amounts = [
        (
            Decimal(str(NUMBERS.get(value, value.replace(",", ".")))),
            normalize_unit(unit),
        )
        for value, unit in measured
    ]
    amounts += [
        (Decimal(str(NUMBERS.get(value, value.replace(",", ".")))), "unit")
        for value in counted
    ]
    monetary = re.findall(
        rf"\b(?:bs|bob|bolivianos)\s*({NUMBER})\b|\b({NUMBER})\s*(?:bs|bob|bolivianos)\b",
        normalized,
    )
    prices = {
        Decimal(str(NUMBERS.get(first or second, (first or second).replace(",", "."))))
        for first, second in monetary
    }
    items = arguments.get("items", [])
    if not isinstance(items, list):
        return ["¿Qué productos y cantidades quieres registrar?"]
    if len(items) > 1 and len(amounts) < len(items):
        return ["Indica la cantidad y unidad de cada producto antes de confirmar."]
    for item in items:
        if not isinstance(item, dict):
            continue
        identifier = item.get("product_id" if kind == "sale" else "ingredient_id")
        if str(identifier) not in allowed:
            return [
                "Necesito confirmar a qué producto o insumo corresponde cada línea."
            ]
        quantity = Decimal(str(item.get("units" if kind == "sale" else "quantity")))
        target = str(item.get("unit", "unit"))
        matches = False
        for value, unit in amounts:
            try:
                if convert_quantity(value, unit, target) == quantity:
                    matches = True
            except (ValueError, InvalidOperation, InvalidBusinessData):
                continue
        if not matches:
            return [
                "Necesito confirmar la cantidad y unidad indicadas antes de registrar la operación."
            ]
        if kind == "purchase":
            total = Decimal(str(item.get("total_price")))
            valid_prices = set(prices)
            if re.search(r"\b(cada|por)\b", normalized):
                valid_prices.update(price * quantity for price in prices)
            if total not in valid_prices:
                return [
                    "Necesito confirmar el precio total pagado por cada insumo antes de registrar la compra."
                ]
        elif item.get("unit_price") is not None:
            price = Decimal(str(item["unit_price"]))
            stored = next(
                (
                    row.get("sale_price")
                    for row in rows
                    if str(row.get("id")) == str(identifier)
                ),
                None,
            )
            if price not in prices and (
                stored is None or price != Decimal(str(stored))
            ):
                return [
                    "Necesito confirmar el precio de venta cobrado antes de registrar la operación."
                ]
    return []
