"""Manage owner-only assistant settings and prompt versions."""

from uuid import UUID

from pulso.application.assistant_guardrails import AssistantGuardrails
from pulso.application.assistant_models import AssistantSettingsData
from pulso.application.assistant_policy import application_settings
from pulso.application.assistant_ports import AssistantSettingsRepository
from pulso.application.ports import BusinessAccessPort
from pulso.domain.exceptions import InvalidBusinessData


class AssistantAdminService:
    """Version the model settings that business owners may change."""

    def __init__(
        self,
        *,
        access: BusinessAccessPort,
        repository: AssistantSettingsRepository,
        guardrails: AssistantGuardrails,
        default_settings: AssistantSettingsData,
    ) -> None:
        """Receive protected access and settings storage."""

        self._access = access
        self._repository = repository
        self._guardrails = guardrails
        self._default_settings = default_settings

    def active(self, *, user_id: UUID, business_id: UUID) -> AssistantSettingsData:
        """Return the active settings to an authorized business owner."""

        self._access.require_owner(user_id=user_id, business_id=business_id)
        return application_settings(
            self._default_settings,
            self._repository.active_settings(business_id=business_id),
        )

    def history(
        self, *, user_id: UUID, business_id: UUID
    ) -> tuple[AssistantSettingsData, ...]:
        """Return configuration history to an authorized business owner."""

        self._access.require_owner(user_id=user_id, business_id=business_id)
        return self._repository.list_settings(business_id=business_id)

    def change_prompt(
        self, *, user_id: UUID, business_id: UUID, system_prompt: str
    ) -> AssistantSettingsData:
        """Append one administrator prompt without changing core rules."""

        self._access.require_owner(user_id=user_id, business_id=business_id)
        clean_prompt = system_prompt.strip()
        if not clean_prompt:
            raise InvalidBusinessData("The system prompt cannot be empty")
        decision = self._guardrails.check_admin_guidance(clean_prompt)
        if not decision.allowed:
            raise InvalidBusinessData(
                "La guía editable no puede cambiar las reglas de seguridad ni solicitar secretos"
            )
        current = self.active(user_id=user_id, business_id=business_id)
        updated = AssistantSettingsData(
            prompt_version=self._next_version(current.prompt_version),
            model_id=current.model_id,
            system_prompt=clean_prompt,
            temperature=current.temperature,
            max_output_tokens=current.max_output_tokens,
        )
        return self._repository.save_settings(
            business_id=business_id,
            actor_id=user_id,
            settings=updated,
            change_type="assistant_prompt_changed",
        )

    @staticmethod
    def _next_version(current: str) -> str:
        """Create a readable version after the latest stored value."""

        prefix, separator, number = current.rpartition("-")
        if separator and number.isdigit():
            return f"{prefix}-{int(number) + 1}"
        return "prompt-2"
