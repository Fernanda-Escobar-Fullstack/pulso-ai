"""Implement business-scoped database storage and access checks."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pulso.domain.exceptions import (
    BusinessAccessDenied,
    RecordNotFound,
    ResourceConflict,
)
from pulso.domain.records import ExpenseData, IngredientData
from pulso.domain.units import normalize_unit
from pulso.infrastructure.database.ingredient_editing import edit_ingredient
from pulso.infrastructure.database.ingredient_lifecycle import check_new_name
from pulso.infrastructure.database.ingredient_prices import current_price
from pulso.infrastructure.database.models import Expense, Ingredient, Membership


class SqlBusinessAccess:
    """Check business roles using the active database transaction."""

    def __init__(self, session: Session) -> None:
        """Receive the database session used by this request."""

        self._session = session

    def _require_roles(
        self, *, user_id: UUID, business_id: UUID, roles: tuple[str, ...]
    ) -> None:
        """Reject a user whose membership does not have an allowed role."""

        statement = select(Membership).where(
            Membership.user_id == user_id,
            Membership.business_id == business_id,
            Membership.role.in_(roles),
        )
        # Do not continue when the user has no matching membership.
        if self._session.scalar(statement) is None:
            raise BusinessAccessDenied("Business access denied")

    def require_reader(self, *, user_id: UUID, business_id: UUID) -> None:
        """Allow any active business member to read business data."""

        self._require_roles(
            user_id=user_id,
            business_id=business_id,
            roles=("owner", "admin", "member"),
        )

    def require_editor(self, *, user_id: UUID, business_id: UUID) -> None:
        """Allow owners and administrators to change business data."""

        self._require_roles(
            user_id=user_id,
            business_id=business_id,
            roles=("owner", "admin"),
        )

    def require_owner(self, *, user_id: UUID, business_id: UUID) -> None:
        """Allow only the business owner to manage membership and settings."""

        self._require_roles(
            user_id=user_id,
            business_id=business_id,
            roles=("owner",),
        )


class SqlIngredientRepository:
    """Store ingredients without mixing data from different businesses."""

    def __init__(self, session: Session) -> None:
        """Use the existing session so callers control the transaction."""
        self._session = session

    def _to_domain(self, ingredient: Ingredient) -> IngredientData:
        """Return an ingredient without exposing the database model."""
        return IngredientData(
            id=ingredient.id,
            business_id=ingredient.business_id,
            name=ingredient.name,
            base_unit=normalize_unit(ingredient.base_unit),
            current_unit_price=current_price(
                self._session, ingredient.business_id, ingredient
            ),
        )

    def create(self, *, business_id: UUID, name: str, base_unit: str) -> IngredientData:
        """Add an ingredient to one business in the current transaction."""
        check_new_name(self._session, business_id, name)
        ingredient = Ingredient(
            business_id=business_id, name=name, base_unit=normalize_unit(base_unit)
        )
        self._session.add(ingredient)
        try:
            self._session.flush()
        except IntegrityError as error:
            # A business cannot store two ingredients with the same name.
            raise ResourceConflict(
                "An ingredient with this name already exists"
            ) from error
        return self._to_domain(ingredient)

    def get(self, *, business_id: UUID, ingredient_id: UUID) -> IngredientData:
        """Look up an ingredient using both business ID and record ID."""
        return self._to_domain(self._get_model(business_id, ingredient_id))

    def _get_model(self, business_id: UUID, ingredient_id: UUID) -> Ingredient:
        """Return the matching row or report that it cannot be found."""
        statement = select(Ingredient).where(
            Ingredient.id == ingredient_id,
            Ingredient.business_id == business_id,
            Ingredient.is_active.is_(True),
        )
        ingredient = self._session.scalar(statement)
        # Do not reveal whether the record exists in another business.
        if ingredient is None:
            raise RecordNotFound("Ingredient not found")
        return ingredient

    def list_for_business(self, *, business_id: UUID) -> list[IngredientData]:
        """Return ingredients filtered by business ID."""
        statement = (
            select(Ingredient)
            .where(
                Ingredient.business_id == business_id, Ingredient.is_active.is_(True)
            )
            .order_by(Ingredient.name)
        )
        # Convert each matching database row to a plain business record.
        return [self._to_domain(item) for item in self._session.scalars(statement)]

    def rename(
        self, *, business_id: UUID, ingredient_id: UUID, name: str
    ) -> IngredientData:
        """Update an ingredient without changing its business owner."""
        return self.edit(
            business_id=business_id,
            ingredient_id=ingredient_id,
            name=name,
            base_unit=None,
            unit_price=None,
        )

    def edit(
        self,
        *,
        business_id: UUID,
        ingredient_id: UUID,
        name: str,
        base_unit: str | None,
        unit_price: Decimal | None,
    ) -> IngredientData:
        ingredient = edit_ingredient(
            self._session, business_id, ingredient_id, name, base_unit, unit_price
        )
        return self._to_domain(ingredient)

    def delete(self, *, business_id: UUID, ingredient_id: UUID) -> None:
        """Delete an ingredient only when it belongs to the business."""

        ingredient = self._get_model(business_id, ingredient_id)
        ingredient.is_active = False
        self._session.flush()


class SqlExpenseRepository:
    """Store expenses with business filters on every lookup."""

    def __init__(self, session: Session) -> None:
        """Use one shared transaction for all expense actions."""
        self._session = session

    @staticmethod
    def _to_domain(expense: Expense) -> ExpenseData:
        """Convert a database expense into plain business data."""
        return ExpenseData(
            id=expense.id,
            business_id=expense.business_id,
            category=expense.category,
            cost_type=expense.cost_type,
            periodicity=expense.periodicity,
            amount=expense.amount,
            period_start=expense.period_start,
            period_end=expense.period_end,
        )

    def _get_model(self, business_id: UUID, expense_id: UUID) -> Expense:
        """Find an expense without reading another business's records."""
        statement = select(Expense).where(
            Expense.id == expense_id, Expense.business_id == business_id
        )
        expense = self._session.scalar(statement)
        # Return the same error for unknown and other-business records.
        if expense is None:
            raise RecordNotFound("Expense not found")
        return expense

    def create(
        self,
        *,
        business_id: UUID,
        category: str,
        cost_type: str,
        periodicity: str,
        amount: Decimal,
        period_start: date,
        period_end: date,
    ) -> ExpenseData:
        """Insert a new expense into the active transaction."""
        expense = Expense(
            business_id=business_id,
            category=category,
            cost_type=cost_type,
            periodicity=periodicity,
            amount=amount,
            period_start=period_start,
            period_end=period_end,
        )
        self._session.add(expense)
        self._session.flush()
        return self._to_domain(expense)

    def get(self, *, business_id: UUID, expense_id: UUID) -> ExpenseData:
        """Read the expense if it belongs to the business."""
        return self._to_domain(self._get_model(business_id, expense_id))

    def list_for_business(self, *, business_id: UUID) -> list[ExpenseData]:
        """Return expenses filtered by business ID."""

        statement = (
            select(Expense)
            .where(Expense.business_id == business_id)
            .order_by(Expense.period_start.desc())
        )
        # Convert each matching database row to a plain business record.
        return [self._to_domain(item) for item in self._session.scalars(statement)]

    def update(
        self,
        *,
        business_id: UUID,
        expense_id: UUID,
        category: str,
        cost_type: str,
        periodicity: str,
        amount: Decimal,
        period_start: date,
        period_end: date,
    ) -> ExpenseData:
        """Update expense details without changing business ownership."""
        expense = self._get_model(business_id, expense_id)
        expense.category = category
        expense.cost_type = cost_type
        expense.periodicity = periodicity
        expense.amount = amount
        expense.period_start = period_start
        expense.period_end = period_end
        self._session.flush()
        return self._to_domain(expense)

    def delete(self, *, business_id: UUID, expense_id: UUID) -> None:
        """Delete an expense only when it belongs to the business."""

        expense = self._get_model(business_id, expense_id)
        self._session.delete(expense)
        self._session.flush()
