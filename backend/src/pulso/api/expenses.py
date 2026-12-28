"""Expose expense operations under a business path."""

from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from pulso.api.dependencies import CurrentUser, ExpenseServiceDependency
from pulso.api.manual_actions import require_manual_confirmation
from pulso.api.schemas import (
    ErrorResponse,
    ExpenseCreateRequest,
    ExpenseResponse,
    ExpenseUpdateRequest,
)

router = APIRouter(
    dependencies=[Depends(require_manual_confirmation)],
    prefix="/businesses/{business_id}/expenses",
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)


@router.post("", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
def create_expense(
    business_id: UUID,
    payload: ExpenseCreateRequest,
    user: CurrentUser,
    service: ExpenseServiceDependency,
) -> ExpenseResponse:
    """Create an expense in a business the user can edit."""

    expense = service.create(
        user_id=user.id,
        business_id=business_id,
        category=payload.category,
        cost_type=payload.cost_type,
        periodicity=payload.periodicity,
        amount=payload.amount,
        period_start=payload.period_start,
        period_end=payload.period_end,
    )
    return ExpenseResponse.from_record(expense)


@router.get("", response_model=list[ExpenseResponse])
def list_expenses(
    business_id: UUID,
    user: CurrentUser,
    service: ExpenseServiceDependency,
) -> list[ExpenseResponse]:
    """List expenses after checking business membership."""

    expenses = service.list_for_business(user_id=user.id, business_id=business_id)
    return [ExpenseResponse.from_record(item) for item in expenses]


@router.get("/{expense_id}", response_model=ExpenseResponse)
def get_expense(
    business_id: UUID,
    expense_id: UUID,
    user: CurrentUser,
    service: ExpenseServiceDependency,
) -> ExpenseResponse:
    """Read an expense that belongs to the selected business."""

    expense = service.get(
        user_id=user.id,
        business_id=business_id,
        expense_id=expense_id,
    )
    return ExpenseResponse.from_record(expense)


@router.patch("/{expense_id}", response_model=ExpenseResponse)
def update_expense(
    business_id: UUID,
    expense_id: UUID,
    payload: ExpenseUpdateRequest,
    user: CurrentUser,
    service: ExpenseServiceDependency,
) -> ExpenseResponse:
    """Change supplied expense fields when the user can edit the business."""

    expense = service.update(
        user_id=user.id,
        business_id=business_id,
        expense_id=expense_id,
        category=payload.category,
        cost_type=payload.cost_type,
        periodicity=payload.periodicity,
        amount=payload.amount,
        period_start=payload.period_start,
        period_end=payload.period_end,
    )
    return ExpenseResponse.from_record(expense)


@router.delete(
    "/{expense_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_expense(
    business_id: UUID,
    expense_id: UUID,
    user: CurrentUser,
    service: ExpenseServiceDependency,
) -> Response:
    """Delete an expense when the user can edit the business."""

    service.delete(user_id=user.id, business_id=business_id, expense_id=expense_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
