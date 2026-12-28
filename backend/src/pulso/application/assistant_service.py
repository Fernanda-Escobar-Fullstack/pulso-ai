"""Coordinate conversations through focused assistant workflows."""

from collections.abc import Iterable
from dataclasses import replace
from uuid import UUID

from pulso.application.assistant_actions import AssistantActions
from pulso.application.assistant_admin_service import (
    AssistantAdminService as AssistantAdminService,
)
from pulso.application.assistant_guardrails import AssistantGuardrails
from pulso.application.assistant_models import (
    AssistantFile,
    AssistantModelRequest,
    AssistantModelResult,
    AssistantReplyData,
    AssistantSettingsData,
    ChatThreadData,
    InputModality,
)
from pulso.application.assistant_plan_stream import PlanStreamingGateway
from pulso.application.assistant_policy import application_settings
from pulso.application.assistant_policy import (
    build_system_instruction as build_system_instruction,
)
from pulso.application.assistant_ports import (
    AssistantHistoryRepository as AssistantHistoryRepository,
)
from pulso.application.assistant_ports import (
    AssistantMediaStorage as AssistantMediaStorage,
)
from pulso.application.assistant_ports import (
    AssistantModelGateway as AssistantModelGateway,
)
from pulso.application.assistant_ports import (
    AssistantRepository as AssistantRepository,
)
from pulso.application.assistant_ports import (
    AssistantRequestLimiter as AssistantRequestLimiter,
)
from pulso.application.assistant_ports import (
    AssistantSettingsRepository as AssistantSettingsRepository,
)
from pulso.application.assistant_streaming import AssistantStreaming
from pulso.application.assistant_tools import AssistantToolRegistry
from pulso.application.ports import BusinessAccessPort
from pulso.application.transaction_context import missing_context, transaction_text
from pulso.domain.exceptions import (
    InvalidBusinessData,
    ModelProviderUnavailable,
    ModelRateLimitExceeded,
)


class AssistantHistoryService:
    """Return conversation history without requiring an AI provider."""

    def __init__(
        self, *, access: BusinessAccessPort, repository: AssistantHistoryRepository
    ) -> None:
        """Receive business access and conversation storage interfaces."""

        self._access = access
        self._repository = repository

    def history(
        self, *, user_id: UUID, business_id: UUID
    ) -> tuple[ChatThreadData, ...]:
        """Return persistent conversations for one user and business."""

        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._repository.list_threads(business_id=business_id, user_id=user_id)


class AssistantService(AssistantActions, AssistantStreaming):
    """Control context, model calls, tools, memory, and confirmations."""

    def __init__(
        self,
        *,
        access: BusinessAccessPort,
        repository: AssistantRepository,
        gateway: AssistantModelGateway,
        tools: AssistantToolRegistry,
        guardrails: AssistantGuardrails,
        media_storage: AssistantMediaStorage,
        rate_limiter: AssistantRequestLimiter,
        default_settings: AssistantSettingsData,
        context_message_limit: int,
    ) -> None:
        """Receive all external operations through injected interfaces."""

        self._access = access
        self._repository = repository
        self._gateway = gateway
        self._tools = tools
        self._guardrails = guardrails
        self._media_storage = media_storage
        self._rate_limiter = rate_limiter
        self._default_settings = default_settings
        self._context_message_limit = context_message_limit

    def reply(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        message: str,
        tab: str,
        thread_id: UUID | None,
        files: Iterable[AssistantFile] = (),
    ) -> AssistantReplyData:
        """Use the same validated turn preparation as streaming."""
        prepared = self._prepare_turn(
            user_id=user_id,
            business_id=business_id,
            message=message,
            tab=tab,
            thread_id=thread_id,
            files=files,
        )
        if isinstance(prepared, AssistantReplyData):
            return prepared
        request, settings, active_thread_id, modality = prepared
        result = self._generate_plan(
            request, settings, business_id, user_id, active_thread_id
        )
        return self._apply_plan(
            result=result,
            user_id=user_id,
            business_id=business_id,
            thread_id=active_thread_id,
            modality=modality,
            user_message=transaction_text(
                message, request.history, context=request.context
            ),
            evidence_context=request.context,
            has_files=bool(request.files),
        )

    def _prepare_turn(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        message: str,
        tab: str,
        thread_id: UUID | None,
        files: Iterable[AssistantFile] = (),
    ) -> (
        AssistantReplyData
        | tuple[AssistantModelRequest, AssistantSettingsData, UUID, InputModality]
    ):
        """Run one assistant turn through the complete safe workflow."""

        self._access.require_reader(user_id=user_id, business_id=business_id)
        self._rate_limiter.check(user_id=user_id, business_id=business_id)
        clean_message = message.strip()
        clean_tab = tab.strip()
        file_items = tuple(files)
        if not clean_message and not file_items:
            raise InvalidBusinessData("A message or file is required")
        if not clean_tab:
            raise InvalidBusinessData("A conversation tab is required")

        active_thread_id = self._repository.get_or_create_thread(
            business_id=business_id,
            user_id=user_id,
            thread_id=thread_id,
            tab=clean_tab,
        )
        history = self._repository.recent_turns(
            business_id=business_id,
            user_id=user_id,
            thread_id=active_thread_id,
            limit=self._context_message_limit,
        )
        decision = self._check_with_history(
            clean_message, bool(file_items), history, clean_tab
        )
        if not decision.allowed:
            return self._blocked_reply(
                active_thread_id, business_id, user_id, decision.reason or "blocked"
            )
        file_items = self._register_files(
            business_id, file_items, user_id, active_thread_id
        )

        modality = self._modality(clean_message, file_items)
        user_text = clean_message or "Archivo enviado para análisis."
        self._repository.add_message(
            business_id=business_id,
            thread_id=active_thread_id,
            role="user",
            text=user_text,
            modality=modality,
            response_data={
                "attachments": [
                    {
                        "id": str(item.asset_id),
                        "name": item.name,
                        "content_type": item.content_type,
                        "size_bytes": len(item.data),
                    }
                    for item in file_items
                ]
            },
        )

        settings = application_settings(
            self._default_settings,
            self._repository.active_settings(business_id=business_id),
        )
        context = self._repository.retrieve_context(
            business_id=business_id,
            user_id=user_id,
            thread_id=active_thread_id,
            query=clean_message,
        )
        if not file_items and not any(
            turn.extracted_data or turn.transcription for turn in history
        ):
            questions = missing_context(
                transaction_text(clean_message, history, context=context), context
            )
            if questions:
                return self._save_reply(
                    active_thread_id, business_id, modality, "\n".join(questions)
                )
        request = AssistantModelRequest(
            system_instruction=build_system_instruction(
                settings,
                tab=clean_tab,
                read_only=False,
            ),
            current_message=user_text,
            context=context,
            history=history,
            files=file_items,
        )
        return request, settings, active_thread_id, modality

    @property
    def supports_plan_stream(self) -> bool:
        return isinstance(self._gateway, PlanStreamingGateway)

    def stream_plan_reply(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        message: str,
        tab: str,
        thread_id: UUID | None,
        files: Iterable[AssistantFile] = (),
    ) -> Iterable[str | AssistantReplyData]:
        """Keep tools and confirmations identical in both response modes."""
        prepared = self._prepare_turn(
            user_id=user_id,
            business_id=business_id,
            message=message,
            tab=tab,
            thread_id=thread_id,
            files=files,
        )
        if isinstance(prepared, AssistantReplyData):
            return (prepared,)
        request, settings, active_thread_id, modality = prepared
        return self._stream_prepared_plan(
            request, settings, active_thread_id, modality, user_id, business_id, message
        )

    def _stream_prepared_plan(
        self,
        request: AssistantModelRequest,
        settings: AssistantSettingsData,
        active_thread_id: UUID,
        modality: InputModality,
        user_id: UUID,
        business_id: UUID,
        message: str,
    ) -> Iterable[str | AssistantReplyData]:
        """Start provider streaming only after request authorization succeeds."""
        if not isinstance(self._gateway, PlanStreamingGateway):
            raise ModelProviderUnavailable("El proveedor no admite planes progresivos.")
        status = "interrupted"
        result = None
        public = ""
        recorded = False
        sent = 0
        try:
            for part in self._gateway.stream_plan(
                request, settings=settings, tools=self._tools.definitions()
            ):
                if part.result is not None:
                    result = part.result
                public += part.text
                if public and not self._guardrails.check_output(public).allowed:
                    raise ModelProviderUnavailable(
                        "No pude mostrar una respuesta segura."
                    )
                end = len(public)
                if end > sent:
                    yield public[sent:end]
                    sent = end
            if result is None:
                raise ModelProviderUnavailable(
                    "La respuesta de Gemini quedó incompleta."
                )
            reply = self._apply_plan(
                result=result,
                user_id=user_id,
                business_id=business_id,
                thread_id=active_thread_id,
                modality=modality,
                user_message=transaction_text(
                    message, request.history, context=request.context
                ),
                evidence_context=request.context,
                has_files=bool(request.files),
            )
            status = "success"
            self._record_plan_usage(
                result, settings, business_id, user_id, active_thread_id, status
            )
            recorded = True
            # The final result replaces fragments only after successful persistence.
            yield reply
        except ModelRateLimitExceeded:
            status = "quota"
            raise
        except Exception:
            status = "error"
            raise
        finally:
            if not recorded:
                self._repository.add_message(
                    business_id=business_id,
                    thread_id=active_thread_id,
                    role="assistant",
                    text="La respuesta se interrumpió. Puedes volver a intentarlo.",
                    modality="text",
                )
                self._record_plan_usage(
                    result, settings, business_id, user_id, active_thread_id, status
                )

    def _record_plan_usage(
        self,
        result: AssistantModelResult | None,
        settings: AssistantSettingsData,
        business_id: UUID,
        user_id: UUID,
        thread_id: UUID,
        status: str,
    ) -> None:
        """Persist final conversation state before announcing success."""
        self._repository.record_usage(
            business_id=business_id,
            user_id=user_id,
            thread_id=thread_id,
            model_id=settings.model_id,
            status=status,
            input_tokens=None if result is None else result.input_tokens,
            output_tokens=None if result is None else result.output_tokens,
            total_tokens=None if result is None else result.total_tokens,
        )

    def _register_files(
        self,
        business_id: UUID,
        files: tuple[AssistantFile, ...],
        user_id: UUID,
        thread_id: UUID,
    ) -> tuple[AssistantFile, ...]:
        """Store private files before sending them to the selected provider."""

        registered: list[AssistantFile] = []
        for item in files:
            storage_key = self._media_storage.save(
                business_id=business_id, name=item.name, data=item.data
            )
            asset_id = self._repository.register_media(
                business_id=business_id,
                media_type=item.content_type,
                storage_key=storage_key,
                user_id=user_id,
                thread_id=thread_id,
                name=item.name,
                size_bytes=len(item.data),
            )
            registered.append(replace(item, asset_id=asset_id))
        return tuple(registered)

    def _generate_plan(
        self,
        request: AssistantModelRequest,
        settings: AssistantSettingsData,
        business_id: UUID,
        user_id: UUID,
        thread_id: UUID,
    ) -> AssistantModelResult:
        """Record actual provider usage before handling the validated result."""

        try:
            result = self._gateway.generate_plan(
                request, settings=settings, tools=self._tools.definitions()
            )
        except Exception as error:
            status = "quota" if isinstance(error, ModelRateLimitExceeded) else "error"
            self._repository.record_usage(
                business_id=business_id,
                user_id=user_id,
                thread_id=thread_id,
                model_id=settings.model_id,
                status=status,
            )
            raise
        self._repository.record_usage(
            business_id=business_id,
            user_id=user_id,
            thread_id=thread_id,
            model_id=settings.model_id,
            status="success",
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            total_tokens=result.total_tokens,
        )
        return result
