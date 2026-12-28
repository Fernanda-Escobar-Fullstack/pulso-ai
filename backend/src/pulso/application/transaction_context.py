"""Ask for missing transaction evidence before presenting a write preview."""

import json
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from pulso.application.assistant_guardrails import AssistantGuardrails
from pulso.application.assistant_models import ConversationTurn
from pulso.application.attachment_evidence import attachment_text

NUMBERS = {
    "un": 1,
    "una": 1,
    "uno": 1,
    "dos": 2,
    "tres": 3,
    "cuatro": 4,
    "cinco": 5,
    "seis": 6,
    "siete": 7,
    "ocho": 8,
    "nueve": 9,
    "diez": 10,
    "doce": 12,
    "quince": 15,
    "veinte": 20,
}
NUMBER = r"(?:\d+(?:[.,]\d+)?|" + "|".join(NUMBERS) + r")"
UNITS = (
    r"(?:kilogramos?|kilos?|kg|gramos?|g|litros?|l|mililitros?|ml|unidades?|units?|und)"
)
MONTHS = {
    name: index
    for index, name in enumerate(
        (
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
        ),
        1,
    )
}


def transaction_kind(text: str) -> str | None:
    normalized = AssistantGuardrails.normalize(text)
    if re.match(
        r"^(cuanto|cuanta|cuantos|cuantas|que|cual|como|muestra|consulta|lista)\b",
        normalized,
    ):
        return None
    if re.search(r"\b(no|sin)\s+(registr\w*|guard\w*|anot\w*)", normalized):
        return None
    if re.search(
        r"\b(compre|compramos|he comprado|compras? realizadas?|(?:registr|anot|guard)\w*.{0,40}\bcompras?)\b",
        normalized,
    ):
        return "purchase"
    if re.search(
        r"\b(vendi|vendimos|he vendido|ventas? realizadas?|(?:registr|anot|guard)\w*.{0,40}\bventas?)\b",
        normalized,
    ):
        return "sale"
    return None


def transaction_text(
    message: str, history: tuple[ConversationTurn, ...], *, context: str = "{}"
) -> str:
    """Use only the current unfinished task in the already authorized conversation."""
    if transaction_kind(message) or re.match(
        r"^(¿|cu[aá]nt|qu[eé]|c[oó]mo|hola)", message.strip(), re.I
    ):
        return message
    selected = [message]
    for turn in reversed(history[-12:]):
        if turn.role == "assistant" and re.search(
            r"operaci[oó]n (?:fue |ya hab[ií]a sido )?confirmada|acci[oó]n cancelada",
            turn.text,
            re.I,
        ):
            break
        if turn.role == "assistant":
            if turn.extracted_data:
                selected.insert(0, attachment_text(turn.extracted_data, context))
            if turn.transcription:
                selected.insert(0, turn.transcription)
        if turn.role == "user":
            selected.insert(0, turn.text)
            if transaction_kind(turn.text):
                return " ".join(selected)
    combined = " ".join(selected)
    return combined if transaction_kind(combined) else message


def stated_date(text: str, today: date | None = None) -> date | None:
    """Resolve explicit calendar dates and unambiguous relative days."""
    normalized = AssistantGuardrails.normalize(text)
    today = today or datetime.now(ZoneInfo("America/La_Paz")).date()
    for word, offset in (("anteayer", -2), ("ayer", -1), ("hoy", 0)):
        if re.search(rf"\b{word}\b", normalized):
            return today + timedelta(days=offset)
    for pattern, order in (
        (r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", (1, 2, 3)),
        (r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", (3, 2, 1)),
    ):
        matches = list(re.finditer(pattern, normalized))
        if matches:
            match = matches[-1]
            try:
                return date(*(int(match.group(index)) for index in order))
            except ValueError:
                return None
    month_match = re.search(
        r"\b(\d{1,2}) (?:de )?(" + "|".join(MONTHS) + r") (?:de )?(\d{4})\b", normalized
    )
    if month_match:
        try:
            return date(
                int(month_match[3]), MONTHS[month_match[2]], int(month_match[1])
            )
        except ValueError:
            return None
    return None


def _records(context: str, kind: str) -> list[dict[str, object]]:
    value: object = json.loads(context)
    rows = (
        value.get("products" if kind == "sale" else "ingredients", [])
        if isinstance(value, dict)
        else []
    )
    return (
        [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []
    )


def matching_records(text: str, context: str, kind: str) -> list[dict[str, object]]:
    words = {
        word.removesuffix("s") if word != "panes" else "pan"
        for word in AssistantGuardrails.normalize(text).split()
    }
    ignored = {"de", "la", "el", "con", "por"}
    rows = _records(context, kind)
    matches = [
        row
        for row in rows
        if words
        & (
            {
                word.removesuffix("s")
                for word in AssistantGuardrails.normalize(
                    str(row.get("name", ""))
                ).split()
            }
            - ignored
        )
    ]
    if len(matches) > 1:
        exact = [
            row
            for row in matches
            if AssistantGuardrails.normalize(str(row.get("name", "")))
            in AssistantGuardrails.normalize(text)
        ]
        return exact
    return matches


def missing_context(text: str, context: str, *, kind: str | None = None) -> list[str]:
    """Require quantity, unit, date, price and a resolvable catalog record."""
    kind = kind or transaction_kind(text)
    if kind is None:
        return []
    normalized = AssistantGuardrails.normalize(text)
    rows = matching_records(text, context, kind)
    questions: list[str] = []
    if not rows:
        questions.append(
            "¿Qué producto vendiste?" if kind == "sale" else "¿Qué insumo compraste?"
        )
    measured = bool(re.search(rf"\b{NUMBER}\s*{UNITS}\b", normalized))
    counted = bool(
        re.search(
            rf"\b(?:compre|compramos|vendi|vendimos)\s+{NUMBER}\s+(?!bolivianos?\b|bs\b)",
            normalized,
        )
    )
    if not measured and not counted:
        questions.append(
            "¿Cuántas unidades vendiste?"
            if kind == "sale"
            else (
                "¿Cuántas unidades compraste?"
                if rows and all(row.get("unit") == "unit" for row in rows)
                else "¿Qué cantidad compraste y en qué unidad?"
            )
        )
    elif (
        kind == "purchase"
        and not measured
        and any(row.get("unit") != "unit" for row in rows)
    ):
        questions.append("¿La cantidad está en kg, gramos, litros, ml o unidades?")
    if stated_date(text) is None:
        questions.append(
            "¿En qué fecha hiciste la venta?"
            if kind == "sale"
            else "¿En qué fecha hiciste la compra?"
        )
    money = bool(
        re.search(
            rf"(?:\b(?:bs|bob|bolivianos)\s*{NUMBER}\b|\b{NUMBER}\s*(?:bs|bob|bolivianos)\b)",
            normalized,
        )
    )
    if not money and (
        kind == "purchase" or any(row.get("sale_price") is None for row in rows)
    ):
        questions.append(
            "¿Cuál fue el precio total pagado?"
            if kind == "purchase"
            else "¿A qué precio vendiste cada producto?"
        )
    if (
        kind == "purchase"
        and money
        and re.search(rf"\ba\s+{NUMBER}", normalized)
        and not re.search(r"\b(total|cada|por|pague|costo)\b", normalized)
    ):
        questions.append("¿El precio indicado es el total o el precio por unidad?")
    return questions


def validate_plan_date(text: str, raw_date: object) -> bool:
    """Reject a model-supplied date that was never stated by the user."""
    expected = stated_date(text)
    if expected is None:
        return False
    try:
        return (
            datetime.fromisoformat(str(raw_date).replace("Z", "+00:00")).date()
            == expected
        )
    except ValueError:
        return False
