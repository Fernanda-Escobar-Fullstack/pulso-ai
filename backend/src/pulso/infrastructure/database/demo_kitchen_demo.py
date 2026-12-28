"""Load owner-authorized fictional demo records without replacing existing data."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pulso.application.management_models import PurchaseLineInput, RecipeItemInput
from pulso.domain.exceptions import InvalidBusinessData
from pulso.infrastructure.database.demo_kitchen_catalog import INGREDIENTS, RECIPES
from pulso.infrastructure.database.ingredient_lifecycle import ingredient_named
from pulso.infrastructure.database.management_repository import SqlManagementRepository
from pulso.infrastructure.database.models import (
    Business,
    Expense,
    Ingredient,
    Product,
    Purchase,
    RecipeVersion,
)
from pulso.infrastructure.database.repositories import (
    SqlBusinessAccess,
    SqlIngredientRepository,
)


def seed_demo_kitchen(
    session: Session,
    *,
    business_id: UUID,
    owner_id: UUID,
    first_date: date = date(2026, 12, 10),
) -> dict[str, int]:
    """Add missing demo records inside one caller-controlled transaction."""
    SqlBusinessAccess(session).require_owner(user_id=owner_id, business_id=business_id)
    business = session.scalar(
        select(Business).where(Business.id == business_id).with_for_update()
    )
    if (
        business is None
        or business.name.casefold() != "demo kitchen"
        or business.currency != "BOB"
    ):
        raise InvalidBusinessData("Selecciona el negocio Demo Kitchen en bolivianos.")
    management = SqlManagementRepository(session)
    ingredients = _ingredients(session, business_id)
    counts = {"purchases": 0, "recipes": 0, "expenses": 0, "sales": 0}
    for offset in range(3):
        day = first_date + timedelta(days=offset)

        if session.scalar(
            select(Purchase.id).where(
                Purchase.business_id == business_id,
                Purchase.record_type == "daily",
                func.date(Purchase.purchased_at) == day.isoformat(),
            )
        ):
            continue
        lines = tuple(
            PurchaseLineInput(
                ingredient_id=ingredients[name].id,
                quantity=Decimal("20") if unit == "unit" else Decimal("2"),
                unit=unit,
                total_price=_unit_price(
                    management, business_id, ingredients[name], price
                )
                * (20 if unit == "unit" else 2),
            )
            for name, unit, price in INGREDIENTS
            if ingredients[name].is_active
        )
        if lines:
            management.create_purchase(
                business_id=business_id,
                purchased_at=datetime.combine(day, datetime.min.time(), tzinfo=UTC),
                supplier_note=None,
                lines=lines,
            )
            counts["purchases"] += 1
    counts["recipes"] = _recipes(session, business_id, ingredients)
    counts["expenses"] = _expenses(session, business_id, first_date)
    return counts


def _ingredients(session: Session, business_id: UUID) -> dict[str, Ingredient]:
    result = {}
    for name, unit, _ in INGREDIENTS:
        existing = ingredient_named(session, business_id, name)
        if existing is None:
            created = SqlIngredientRepository(session).create(
                business_id=business_id, name=name, base_unit=unit
            )
            existing = session.get(Ingredient, created.id)
        if existing is None or existing.base_unit != unit:
            raise InvalidBusinessData(
                f"Revisa la unidad existente de {name}; no se modificó."
            )
        result[name] = existing
    return result


def _recipes(
    session: Session, business_id: UUID, ingredients: dict[str, Ingredient]
) -> int:
    created = 0
    management = SqlManagementRepository(session)
    for name, rows in RECIPES.items():
        product = session.scalar(
            select(Product).where(
                Product.business_id == business_id, Product.name == name
            )
        )
        if product is None:
            product = Product(business_id=business_id, name=name, sale_price=None)
            session.add(product)
            session.flush()
        existing = session.scalar(
            select(RecipeVersion.id).where(
                RecipeVersion.business_id == business_id,
                RecipeVersion.product_id == product.id,
            )
        )
        if (
            existing
            or not product.is_active
            or any(not ingredients[row[0]].is_active for row in rows)
        ):
            continue
        management.create_recipe(
            business_id=business_id,
            product_id=product.id,
            yield_units=Decimal("1"),
            preparation="",
            items=tuple(
                RecipeItemInput(
                    ingredient_id=ingredients[item].id,
                    quantity=Decimal(amount),
                    unit=unit,
                )
                for item, amount, unit in rows
            ),
        )
        created += 1
    return created


def _expenses(session: Session, business_id: UUID, day: date) -> int:
    start = day.replace(day=1)
    end = (
        start.replace(year=start.year + 1, month=1)
        if start.month == 12
        else start.replace(month=start.month + 1)
    ) - timedelta(days=1)
    created = 0
    for category, amount in [
        ("Alquiler", "1800"),
        ("Salarios", "3000"),
        ("Servicios", "350"),
    ]:
        existing = session.scalar(
            select(Expense.id).where(
                Expense.business_id == business_id,
                Expense.category == category,
                Expense.period_start == start,
                Expense.period_end == end,
            )
        )
        if existing:
            continue
        session.add(
            Expense(
                business_id=business_id,
                category=category,
                amount=Decimal(amount),
                cost_type="fixed",
                periodicity="monthly",
                period_start=start,
                period_end=end,
            )
        )
        created += 1
    session.flush()
    return created


def _unit_price(
    management: SqlManagementRepository,
    business_id: UUID,
    ingredient: Ingredient,
    fallback: str,
) -> Decimal:
    """Preserve existing price evidence when loading additional demo purchases."""
    history = management.price_history(
        business_id=business_id, ingredient_id=ingredient.id
    )
    return history[-1].unit_price if history else Decimal(fallback)
