"""Provide a fictional catalog for repeatable demonstrations."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Date, func, select
from sqlalchemy.orm import Session

from pulso.application.management_models import RecipeItemInput
from pulso.domain.exceptions import InvalidBusinessData
from pulso.infrastructure.database.ingredient_editing import edit_ingredient
from pulso.infrastructure.database.ingredient_lifecycle import ingredient_named
from pulso.infrastructure.database.ingredient_prices import current_price
from pulso.infrastructure.database.management_repository import SqlManagementRepository
from pulso.infrastructure.database.models import Business, Ingredient, Product, Purchase
from pulso.infrastructure.database.repositories import (
    SqlBusinessAccess,
    SqlIngredientRepository,
)

INGREDIENTS = (
    ("Pan de hamburguesa", "unit", "2"),
    ("Carne molida de res", "kg", "108"),
    ("Queso cheddar", "kg", "140"),
    ("Tocino", "kg", "124"),
    ("Lechuga", "kg", "12"),
    ("Tomate", "kg", "40"),
    ("Cebolla", "kg", "20"),
    ("Mayonesa", "kg", "98"),
    ("Ketchup", "kg", "98"),
    ("Aceite", "l", "44"),
    ("Empaque", "unit", "4"),
)
COMMON = (
    ("Pan de hamburguesa", "1", "unit"),
    ("Carne molida de res", "150", "g"),
    ("Mayonesa", "15", "g"),
    ("Ketchup", "15", "g"),
    ("Aceite", "10", "ml"),
    ("Empaque", "1", "unit"),
)
RECIPES = {
    "Hamburguesa Clásica": (
        *COMMON,
        ("Lechuga", "20", "g"),
        ("Tomate", "30", "g"),
        ("Cebolla", "20", "g"),
    ),
    "Cheeseburger": (
        *COMMON,
        ("Queso cheddar", "20", "g"),
        ("Lechuga", "20", "g"),
        ("Tomate", "30", "g"),
    ),
    "Bacon Burger": (
        *COMMON,
        ("Queso cheddar", "20", "g"),
        ("Tocino", "40", "g"),
        ("Cebolla", "20", "g"),
    ),
}
EXPECTED_COSTS = {
    "Hamburguesa Clásica": Decimal("27.42"),
    "Cheeseburger": Decimal("29.82"),
    "Bacon Burger": Decimal("33.74"),
}


def reconcile_demo_kitchen(
    session: Session, *, business_id: UUID, owner_id: UUID
) -> dict[str, int]:
    """Append current corrections while retaining all existing purchases and sale snapshots."""
    SqlBusinessAccess(session).require_owner(user_id=owner_id, business_id=business_id)
    business = session.scalar(
        select(Business).where(Business.id == business_id).with_for_update()
    )
    if (
        business is None
        or business.name != "Demo Kitchen"
        or business.currency != "BOB"
    ):
        raise InvalidBusinessData(
            "La corrección solo corresponde a Demo Kitchen en bolivianos."
        )
    counts = {"ingredients_created": 0, "prices_updated": 0, "recipes_versioned": 0}
    _rename_legacy(session, business_id)
    rows: dict[str, Ingredient] = {}
    for name, unit, amount in INGREDIENTS:
        ingredient = ingredient_named(session, business_id, name)
        if ingredient is None:
            record = SqlIngredientRepository(session).create(
                business_id=business_id, name=name, base_unit=unit
            )
            ingredient = session.get(Ingredient, record.id)
            counts["ingredients_created"] += 1
        if ingredient is None:
            raise InvalidBusinessData("No se pudo resolver el insumo.")
        ingredient.is_active = True
        if (
            current_price(session, business_id, ingredient) != Decimal(amount)
            or ingredient.base_unit != unit
        ):
            edit_ingredient(
                session, business_id, ingredient.id, name, unit, Decimal(amount)
            )
            counts["prices_updated"] += 1
        rows[name] = ingredient
    counts["recipes_versioned"] = _update_recipes(session, business_id, rows)
    purchase_day = func.date(Purchase.purchased_at, type_=Date)
    days = [
        str(day)
        for day in session.scalars(
            select(purchase_day)
            .where(Purchase.business_id == business_id, Purchase.record_type == "daily")
            .distinct()
            .order_by(purchase_day)
            .limit(3)
        )
    ]
    if len(days) == 3 and all(
        (date.fromisoformat(days[index + 1]) - date.fromisoformat(days[index])).days
        == 1
        for index in range(2)
    ):
        business.preferences = {
            **(business.preferences or {}),
            "sales_plan_dates": days,
        }
    for name, expected in EXPECTED_COSTS.items():
        product = session.scalar(
            select(Product).where(
                Product.business_id == business_id, Product.name == name
            )
        )
        if (
            product is None
            or SqlManagementRepository(session).recipe_unit_cost(
                business_id=business_id, product_id=product.id
            )
            != expected
        ):
            raise InvalidBusinessData(
                f"El costo calculado de {name} no coincide; se canceló la corrección."
            )
    return counts


def _rename_legacy(session: Session, business_id: UUID) -> None:
    for old, new in [
        ("Carne molida", "Carne molida de res"),
        ("Queso", "Queso cheddar"),
    ]:
        legacy = ingredient_named(session, business_id, old)
        if legacy is None:
            continue
        if ingredient_named(session, business_id, new) is None:
            edit_ingredient(session, business_id, legacy.id, new, None, None)
        else:
            legacy.is_active = False
    generic = ingredient_named(session, business_id, "Salsa")
    if generic is not None:
        generic.is_active = False
    session.flush()


def _update_recipes(
    session: Session, business_id: UUID, rows: dict[str, Ingredient]
) -> int:
    management = SqlManagementRepository(session)
    changed = 0
    for name, ingredients in RECIPES.items():
        product = session.scalar(
            select(Product).where(
                Product.business_id == business_id, Product.name == name
            )
        )
        if product is None:
            product = Product(business_id=business_id, name=name, sale_price=None)
            session.add(product)
            session.flush()
        items = tuple(
            RecipeItemInput(
                ingredient_id=rows[item].id, quantity=Decimal(amount), unit=unit
            )
            for item, amount, unit in ingredients
        )
        current = management.get_product(
            business_id=business_id, product_id=product.id
        ).recipe
        desired = {(item.ingredient_id, item.quantity, item.unit) for item in items}
        actual = (
            set()
            if current is None
            else {
                (item.ingredient_id, item.quantity, item.unit) for item in current.items
            }
        )
        if current is not None and current.yield_units == 1 and actual == desired:
            continue
        management.create_recipe(
            business_id=business_id,
            product_id=product.id,
            yield_units=Decimal("1"),
            preparation=current.preparation if current else "",
            items=items,
        )
        changed += 1
    return changed
