"""Validate, correct, and confirm protected assistant actions."""

from uuid import UUID

from pulso.application.assistant_models import PendingActionData
from pulso.application.assistant_ports import AssistantRepository
from pulso.application.assistant_tools import AssistantToolRegistry
from pulso.application.ports import BusinessAccessPort
from pulso.domain.exceptions import InvalidBusinessData
from pulso.observability.events import track_tool_execution


class AssistantActions:
    """Keep action permissions separate from model responses."""

    _access: BusinessAccessPort
    _repository: AssistantRepository
    _tools: AssistantToolRegistry

    def __init__(
        self,
        *,
        access: BusinessAccessPort,
        repository: AssistantRepository,
        tools: AssistantToolRegistry,
    ) -> None:
        """Confirm saved actions without needing an available model provider."""
        self._access = access
        self._repository = repository
        self._tools = tools

    def confirm_action(
        self, *, user_id: UUID, business_id: UUID, action_id: UUID
    ) -> tuple[str, dict[str, object]]:
        """Run one protected write after an explicit user confirmation."""

        self._access.require_editor(user_id=user_id, business_id=business_id)
        with track_tool_execution(tool="confirmed_assistant_action"):
            return self._repository.confirm_action(
                business_id=business_id,
                actor_id=user_id,
                action_id=action_id,
            )

    def confirm_ingredient_archive(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        ingredient_id: UUID,
        action_id: UUID | None,
    ) -> None:
        """Bind the legacy delete endpoint to the exact reviewed ingredient."""
        self._access.require_editor(user_id=user_id, business_id=business_id)
        if action_id is None:
            raise InvalidBusinessData(
                "Primero revisa los productos afectados y confirma la operación."
            )
        action = self._repository.get_pending_action(
            business_id=business_id, actor_id=user_id, action_id=action_id
        )
        if (
            action.action_type != "set_ingredient_active"
            or action.preview.get("is_active") is not False
            or action.preview.get("ingredient_id") != str(ingredient_id)
        ):
            raise InvalidBusinessData("La confirmación no corresponde a este insumo.")
        self.confirm_action(
            user_id=user_id, business_id=business_id, action_id=action_id
        )

    def reject_action(
        self, *, user_id: UUID, business_id: UUID, action_id: UUID
    ) -> PendingActionData:
        """Cancel one protected write before it reaches business tables."""

        self._access.require_editor(user_id=user_id, business_id=business_id)
        return self._repository.reject_action(
            business_id=business_id,
            actor_id=user_id,
            action_id=action_id,
        )

    def correct_action(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        action_id: UUID,
        preview: dict[str, object],
    ) -> PendingActionData:
        """Validate user corrections before replacing an action preview."""

        self._access.require_editor(user_id=user_id, business_id=business_id)
        current = self._repository.get_pending_action(
            business_id=business_id,
            actor_id=user_id,
            action_id=action_id,
        )
        validated = self._tools.validate(current.action_type, preview)
        preview = self._repository.prepare_preview(
            business_id=business_id,
            action_type=current.action_type,
            preview=validated.arguments,
            actor_id=user_id,
        )
        return self._repository.update_pending_action(
            business_id=business_id,
            actor_id=user_id,
            action_id=action_id,
            preview=preview,
        )
