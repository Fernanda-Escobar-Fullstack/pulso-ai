"""Handle business expenses without depending on the database library."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from pulso.application.ports import BusinessAccessPort, ExpenseRepositoryPort
from pulso.domain.exceptions import InvalidBusinessData
from pulso.domain.records import ExpenseData


class ExpenseService:
    """Check permissions and amounts before changing expenses."""

    def __init__(
        self, *, access: BusinessAccessPort, expenses: ExpenseRepositoryPort
    ) -> None:
        """Receive the access checker and expense storage."""

        # Store the services used to check access and save expenses.
        self._access = access
        self._expenses = expenses

    def create(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        category: str,
        cost_type: str = "fixed",
        periodicity: str = "monthly",
        amount: Decimal,
        period_start: date,
        period_end: date,
    ) -> ExpenseData:
        """Add a validated expense to a business the user can edit."""

        # Owners and administrators can change business records.
        self._access.require_editor(user_id=user_id, business_id=business_id)
        self._check_amount(amount)

        # Reject dates that would create an invalid accounting period.
        if period_end < period_start:
            raise InvalidBusinessData("Period end must follow period start")

        # Every expense needs a descriptive category.
        if not category.strip():
            raise InvalidBusinessData("Category is required")
        self._check_classification(cost_type, periodicity)
        return self._expenses.create(
            business_id=business_id,
            category=category.strip(),
            cost_type=cost_type,
            periodicity=periodicity,
            amount=amount,
            period_start=period_start,
            period_end=period_end,
        )

    def get(self, *, user_id: UUID, business_id: UUID, expense_id: UUID) -> ExpenseData:
        """Read an expense after checking business membership."""

        # Every business member can read business records.
        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._expenses.get(business_id=business_id, expense_id=expense_id)

    def list_for_business(
        self, *, user_id: UUID, business_id: UUID
    ) -> list[ExpenseData]:
        """List expenses that belong to the selected business."""

        # Every business member can read business records.
        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._expenses.list_for_business(business_id=business_id)

    def update(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        expense_id: UUID,
        category: str | None,
        cost_type: str | None,
        periodicity: str | None,
        amount: Decimal | None,
        period_start: date | None,
        period_end: date | None,
    ) -> ExpenseData:
        """Update supplied expense fields after validating edit permissions."""

        # Owners and administrators can change business records.
        self._access.require_editor(user_id=user_id, business_id=business_id)
        current = self._expenses.get(business_id=business_id, expense_id=expense_id)
        new_amount = current.amount if amount is None else amount
        new_category = current.category if category is None else category.strip()
        new_cost_type = current.cost_type if cost_type is None else cost_type
        new_periodicity = current.periodicity if periodicity is None else periodicity
        new_start = current.period_start if period_start is None else period_start
        new_end = current.period_end if period_end is None else period_end
        self._check_amount(new_amount)
        self._check_classification(new_cost_type, new_periodicity)
        if not new_category:
            raise InvalidBusinessData("La categoría es obligatoria")
        if new_end < new_start:
            raise InvalidBusinessData(
                "La fecha final debe ser posterior a la fecha inicial"
            )
        return self._expenses.update(
            business_id=business_id,
            expense_id=expense_id,
            category=new_category,
            cost_type=new_cost_type,
            periodicity=new_periodicity,
            amount=new_amount,
            period_start=new_start,
            period_end=new_end,
        )

    def change_amount(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        expense_id: UUID,
        amount: Decimal,
    ) -> ExpenseData:
        """Keep the original amount-only operation for existing clients."""

        return self.update(
            user_id=user_id,
            business_id=business_id,
            expense_id=expense_id,
            category=None,
            cost_type=None,
            periodicity=None,
            amount=amount,
            period_start=None,
            period_end=None,
        )

    @staticmethod
    def _check_classification(cost_type: str, periodicity: str) -> None:
        if cost_type not in {"fixed", "variable"}:
            raise InvalidBusinessData("El tipo de costo debe ser fixed o variable")
        if periodicity not in {"one_time", "weekly", "monthly", "yearly"}:
            raise InvalidBusinessData("La periodicidad no es válida")

    def delete(self, *, user_id: UUID, business_id: UUID, expense_id: UUID) -> None:
        """Delete an expense after checking edit permissions."""

        # Owners and administrators can change business records.
        self._access.require_editor(user_id=user_id, business_id=business_id)
        self._expenses.delete(business_id=business_id, expense_id=expense_id)

    @staticmethod
    def _check_amount(amount: Decimal) -> None:
        """Reject negative, infinite, or overly precise money values."""

        # Keep amounts finite and nonnegative.
        if not amount.is_finite() or amount < 0:
            raise InvalidBusinessData("Amount must be a valid nonnegative number")

        # Read the decimal exponent to check the number of decimal places.
        exponent = amount.as_tuple().exponent

        # Reject money values with more than two decimal places.
        if isinstance(exponent, int) and exponent < -2:
            raise InvalidBusinessData("Amount cannot have more than two decimals")
