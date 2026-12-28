"""Keep measurement units consistent across every application boundary."""

from decimal import Decimal
from typing import Literal

from pulso.domain.exceptions import InvalidBusinessData

UnitCode = Literal["kg", "g", "l", "ml", "unit"]

UNIT_ALIASES: dict[str, UnitCode] = {
    "kg": "kg",
    "kilo": "kg",
    "kilos": "kg",
    "kilogramo": "kg",
    "kilogramos": "kg",
    "g": "g",
    "gramo": "g",
    "gramos": "g",
    "l": "l",
    "litro": "l",
    "litros": "l",
    "ml": "ml",
    "mililitro": "ml",
    "mililitros": "ml",
    "unit": "unit",
    "unidad": "unit",
    "unidades": "unit",
    "und": "unit",
}


def normalize_unit(value: object) -> UnitCode:
    """Convert natural Spanish unit names to one stored unit code."""

    if not isinstance(value, str):
        raise ValueError("The unit must be text")
    normalized = value.strip().casefold()
    unit = UNIT_ALIASES.get(normalized)
    if unit is None:
        raise ValueError("The unit must be kg, g, l, ml, or unit")
    return unit


UNIT_GROUPS = {"kg": "mass", "g": "mass", "l": "volume", "ml": "volume", "unit": "unit"}
UNIT_FACTORS = {
    "kg": Decimal("1000"),
    "g": Decimal("1"),
    "l": Decimal("1000"),
    "ml": Decimal("1"),
    "unit": Decimal("1"),
}


def convert_quantity(quantity: Decimal, source: str, target: str) -> Decimal:
    """Convert compatible measurements without guessing package sizes or densities."""
    source = normalize_unit(source)
    target = normalize_unit(target)
    if UNIT_GROUPS[source] != UNIT_GROUPS[target]:
        raise InvalidBusinessData(
            "No se puede convertir esa unidad sin conocer su equivalencia."
        )
    return quantity * UNIT_FACTORS[source] / UNIT_FACTORS[target]
