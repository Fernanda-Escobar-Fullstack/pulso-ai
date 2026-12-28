"""Expose business and membership operations."""

from uuid import UUID

from fastapi import APIRouter, Response, status

from pulso.api.dependencies import BusinessServiceDependency, CurrentUser
from pulso.api.schemas import (
    BusinessCreateRequest,
    BusinessMemberCreateRequest,
    BusinessMemberResponse,
    BusinessMemberRoleRequest,
    BusinessResponse,
    BusinessUpdateRequest,
    ErrorResponse,
)

router = APIRouter(
    prefix="/businesses",
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)


@router.post("", response_model=BusinessResponse, status_code=status.HTTP_201_CREATED)
def create_business(
    payload: BusinessCreateRequest,
    user: CurrentUser,
    service: BusinessServiceDependency,
) -> BusinessResponse:
    """Create a business and assign its creator as the owner."""

    business = service.create(
        user_id=user.id,
        name=payload.name,
        currency=payload.currency,
        business_type=payload.business_type,
        preferences=payload.preferences,
    )
    return BusinessResponse.from_record(business)


@router.get("", response_model=list[BusinessResponse])
def list_businesses(
    user: CurrentUser,
    service: BusinessServiceDependency,
) -> list[BusinessResponse]:
    """Return only businesses linked to the current account."""

    businesses = service.list_for_user(user_id=user.id)
    return [BusinessResponse.from_record(item) for item in businesses]


@router.get("/{business_id}", response_model=BusinessResponse)
def get_business(
    business_id: UUID,
    user: CurrentUser,
    service: BusinessServiceDependency,
) -> BusinessResponse:
    """Return a business after checking the user's membership."""

    business = service.get(user_id=user.id, business_id=business_id)
    return BusinessResponse.from_record(business)


@router.patch("/{business_id}", response_model=BusinessResponse)
def update_business(
    business_id: UUID,
    payload: BusinessUpdateRequest,
    user: CurrentUser,
    service: BusinessServiceDependency,
) -> BusinessResponse:
    """Update a business when the current user is its owner."""

    business = service.update(
        user_id=user.id,
        business_id=business_id,
        name=payload.name,
        currency=payload.currency,
        business_type=payload.business_type,
        preferences=payload.preferences,
    )
    return BusinessResponse.from_record(business)


@router.get("/{business_id}/members", response_model=list[BusinessMemberResponse])
def list_members(
    business_id: UUID,
    user: CurrentUser,
    service: BusinessServiceDependency,
) -> list[BusinessMemberResponse]:
    """List members when the current user can manage business data."""

    members = service.list_members(user_id=user.id, business_id=business_id)
    return [BusinessMemberResponse.from_record(item) for item in members]


@router.post(
    "/{business_id}/members",
    response_model=BusinessMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_member(
    business_id: UUID,
    payload: BusinessMemberCreateRequest,
    user: CurrentUser,
    service: BusinessServiceDependency,
) -> BusinessMemberResponse:
    """Add an existing account as an administrator or member."""

    member = service.add_member(
        user_id=user.id,
        business_id=business_id,
        email=str(payload.email),
        role=payload.role,
    )
    return BusinessMemberResponse.from_record(member)


@router.patch(
    "/{business_id}/members/{member_id}",
    response_model=BusinessMemberResponse,
)
def update_member_role(
    business_id: UUID,
    member_id: UUID,
    payload: BusinessMemberRoleRequest,
    user: CurrentUser,
    service: BusinessServiceDependency,
) -> BusinessMemberResponse:
    """Change a member role when the current user is the owner."""

    member = service.update_member_role(
        actor_id=user.id,
        business_id=business_id,
        member_id=member_id,
        role=payload.role,
    )
    return BusinessMemberResponse.from_record(member)


@router.delete(
    "/{business_id}/members/{member_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
def remove_member(
    business_id: UUID,
    member_id: UUID,
    user: CurrentUser,
    service: BusinessServiceDependency,
) -> Response:
    """Remove a member when the current user is the owner."""

    service.remove_member(
        actor_id=user.id,
        business_id=business_id,
        member_id=member_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
