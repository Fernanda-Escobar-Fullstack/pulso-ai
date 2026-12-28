"""Expose ingredient operations under a business path."""

from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from pulso.api.dependencies import (
    AssistantActionsDependency,
    CurrentUser,
    IngredientServiceDependency,
)
from pulso.api.manual_actions import require_manual_confirmation
from pulso.api.schemas import (
    ErrorResponse,
    IngredientCreateRequest,
    IngredientResponse,
    IngredientUpdateRequest,
)

router = APIRouter(
    dependencies=[Depends(require_manual_confirmation)],
    prefix="/businesses/{business_id}/ingredients",
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)


@router.post("", response_model=IngredientResponse, status_code=status.HTTP_201_CREATED)
def create_ingredient(
    business_id: UUID,
    payload: IngredientCreateRequest,
    user: CurrentUser,
    service: IngredientServiceDependency,
) -> IngredientResponse:
    """Create an ingredient in a business the user can edit."""

    ingredient = service.create(
        user_id=user.id,
        business_id=business_id,
        name=payload.name,
        base_unit=payload.base_unit,
    )
    if payload.unit_price is not None:
        ingredient = service.edit(
            user_id=user.id,
            business_id=business_id,
            ingredient_id=ingredient.id,
            name=ingredient.name,
            base_unit=ingredient.base_unit,
            unit_price=payload.unit_price,
        )
    return IngredientResponse.from_record(ingredient)


@router.get("", response_model=list[IngredientResponse])
def list_ingredients(
    business_id: UUID,
    user: CurrentUser,
    service: IngredientServiceDependency,
) -> list[IngredientResponse]:
    """List ingredients after checking business membership."""

    ingredients = service.list_for_business(user_id=user.id, business_id=business_id)
    return [IngredientResponse.from_record(item) for item in ingredients]


@router.get("/{ingredient_id}", response_model=IngredientResponse)
def get_ingredient(
    business_id: UUID,
    ingredient_id: UUID,
    user: CurrentUser,
    service: IngredientServiceDependency,
) -> IngredientResponse:
    """Read an ingredient that belongs to the selected business."""

    ingredient = service.get(
        user_id=user.id,
        business_id=business_id,
        ingredient_id=ingredient_id,
    )
    return IngredientResponse.from_record(ingredient)


@router.patch("/{ingredient_id}", response_model=IngredientResponse)
def update_ingredient(
    business_id: UUID,
    ingredient_id: UUID,
    payload: IngredientUpdateRequest,
    user: CurrentUser,
    service: IngredientServiceDependency,
) -> IngredientResponse:
    """Rename an ingredient when the user can edit the business."""

    ingredient = service.edit(
        user_id=user.id,
        business_id=business_id,
        ingredient_id=ingredient_id,
        name=payload.name,
        base_unit=payload.base_unit,
        unit_price=payload.unit_price,
    )
    return IngredientResponse.from_record(ingredient)


@router.delete(
    "/{ingredient_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def delete_ingredient(
    business_id: UUID,
    ingredient_id: UUID,
    user: CurrentUser,
    service: AssistantActionsDependency,
    confirmation_id: UUID | None = None,
) -> Response:
    """Require a reviewed pending action, including for direct API callers."""
    service.confirm_ingredient_archive(
        user_id=user.id,
        business_id=business_id,
        ingredient_id=ingredient_id,
        action_id=confirmation_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
