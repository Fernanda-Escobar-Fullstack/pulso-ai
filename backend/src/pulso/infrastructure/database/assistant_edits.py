"""Apply approved catalog and expense edits with existing business checks."""

from uuid import UUID

from sqlalchemy.orm import Session

from pulso.application.assistant_tools import (
    RenameIngredientArguments,
    RenameProductArguments,
    SetProductPhotoArguments,
    UpdateExpenseArguments,
)
from pulso.domain.exceptions import InvalidBusinessData
from pulso.infrastructure.database.management_repository import SqlManagementRepository
from pulso.infrastructure.database.repositories import (
    SqlExpenseRepository,
    SqlIngredientRepository,
)


def execute_edit(
    session: Session, business_id: UUID, action: str, values: dict[str, object]
) -> dict[str, object]:
    """Validate arguments again at the final persistence boundary."""
    if action == "set_product_photo":
        photo = SetProductPhotoArguments.model_validate(values)
        management = SqlManagementRepository(session)
        old = management.get_product(
            business_id=business_id, product_id=photo.product_id
        )
        changed = management.update_product(
            business_id=business_id,
            product_id=old.id,
            name=old.name,
            photo_id=photo.photo_id,
            sale_price=old.sale_price,
        )
        return {"product_id": str(changed.id), "photo_id": str(changed.photo_id)}
    if action == "rename_ingredient":
        ingredient = RenameIngredientArguments.model_validate(values)
        updated = SqlIngredientRepository(session).rename(
            business_id=business_id,
            ingredient_id=ingredient.ingredient_id,
            name=ingredient.name.strip(),
        )
        return {"ingredient_id": str(updated.id), "name": updated.name}
    if action == "rename_product":
        product = RenameProductArguments.model_validate(values)
        management = SqlManagementRepository(session)
        old = management.get_product(
            business_id=business_id, product_id=product.product_id
        )
        changed = management.update_product(
            business_id=business_id,
            product_id=old.id,
            name=product.name.strip(),
            photo_id=old.photo_id,
            sale_price=old.sale_price,
        )
        return {"product_id": str(changed.id), "name": changed.name}
    if action == "update_expense":
        expense = UpdateExpenseArguments.model_validate(values)
        if expense.period_end < expense.period_start:
            raise InvalidBusinessData("Revisa el período del gasto.")
        saved = SqlExpenseRepository(session).update(
            business_id=business_id,
            expense_id=expense.expense_id,
            category=expense.category,
            cost_type=expense.cost_type,
            periodicity=expense.periodicity,
            amount=expense.amount,
            period_start=expense.period_start,
            period_end=expense.period_end,
        )
        return {"expense_id": str(saved.id), "amount": str(saved.amount)}
    raise InvalidBusinessData("Acción no permitida")
