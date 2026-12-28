"""Expose protected assistant configuration endpoints."""

from uuid import UUID

from fastapi import APIRouter

from pulso.api.assistant_schemas import (
    AssistantSettingsResponse,
    AssistantSettingsUpdateRequest,
    SystemPromptUpdateRequest,
)
from pulso.api.dependencies import AssistantAdminServiceDependency, CurrentUser

router = APIRouter(prefix="/businesses/{business_id}/admin/assistant")


@router.get("/settings", response_model=AssistantSettingsResponse)
def get_settings(
    business_id: UUID,
    user: CurrentUser,
    service: AssistantAdminServiceDependency,
) -> AssistantSettingsResponse:
    """Return active settings to the business owner."""

    settings = service.active(user_id=user.id, business_id=business_id)
    return AssistantSettingsResponse.from_record(settings)


@router.get("/settings/history", response_model=list[AssistantSettingsResponse])
def get_settings_history(
    business_id: UUID,
    user: CurrentUser,
    service: AssistantAdminServiceDependency,
) -> list[AssistantSettingsResponse]:
    """Return every stored assistant configuration version."""

    settings = service.history(user_id=user.id, business_id=business_id)
    return [AssistantSettingsResponse.from_record(item) for item in settings]


@router.patch("/system-prompt", response_model=AssistantSettingsResponse)
def update_system_prompt(
    business_id: UUID,
    payload: SystemPromptUpdateRequest,
    user: CurrentUser,
    service: AssistantAdminServiceDependency,
) -> AssistantSettingsResponse:
    """Append editable guidance without changing mandatory core rules."""

    settings = service.change_prompt(
        user_id=user.id,
        business_id=business_id,
        system_prompt=payload.system_prompt,
    )
    return AssistantSettingsResponse.from_record(settings)


@router.patch("/settings", response_model=AssistantSettingsResponse)
def update_settings(
    business_id: UUID,
    payload: AssistantSettingsUpdateRequest,
    user: CurrentUser,
    service: AssistantAdminServiceDependency,
) -> AssistantSettingsResponse:
    """Save business instructions without accepting provider parameters."""

    settings = service.change_prompt(
        user_id=user.id,
        business_id=business_id,
        system_prompt=payload.system_prompt,
    )
    return AssistantSettingsResponse.from_record(settings)
