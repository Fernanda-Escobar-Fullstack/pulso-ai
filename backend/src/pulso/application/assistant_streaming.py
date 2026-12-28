"""Stream provider text without collecting the entire answer first."""

from collections.abc import Iterable
from typing import Protocol, runtime_checkable
from uuid import UUID

from pulso.application.assistant_guardrails import GuardrailDecision
from pulso.application.assistant_models import (
    AssistantModelRequest,
    AssistantSettingsData,
    AssistantStreamPart,
    ConversationTurn,
    InputModality,
)
from pulso.application.assistant_policy import (
    application_settings,
    build_system_instruction,
)
from pulso.application.assistant_ports import (
    AssistantModelGateway,
    AssistantRequestLimiter,
)
from pulso.application.assistant_responses import AssistantResponses
from pulso.domain.exceptions import (
    InvalidBusinessData,
    ModelProviderUnavailable,
    ModelRateLimitExceeded,
)


@runtime_checkable
class UsageStreamingGateway(Protocol):
    """Describe optional real token counts on streamed responses."""

    def stream_parts(
        self, request: AssistantModelRequest, *, settings: AssistantSettingsData
    ) -> Iterable[AssistantStreamPart]: ...


class AssistantStreaming(AssistantResponses):
    """Reuse response guards while streaming real provider fragments."""

    _gateway: AssistantModelGateway
    _rate_limiter: AssistantRequestLimiter
    _default_settings: AssistantSettingsData
    _context_message_limit: int

    def stream_reply(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        message: str,
        tab: str,
        thread_id: UUID | None,
    ) -> tuple[UUID, InputModality, Iterable[str]]:
        """Prepare and stream one read-only text answer from the provider."""

        self._access.require_reader(user_id=user_id, business_id=business_id)
        self._rate_limiter.check(user_id=user_id, business_id=business_id)
        clean_message = message.strip()
        clean_tab = tab.strip()
        if not clean_message:
            raise InvalidBusinessData("El modo streaming necesita un mensaje de texto")
        if not clean_tab:
            raise InvalidBusinessData("La pestaña de conversación es obligatoria")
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
        decision = self._check_with_history(clean_message, False, history, clean_tab)
        if not decision.allowed:
            reply = self._blocked_reply(
                active_thread_id, business_id, user_id, decision.reason or "blocked"
            )
            return active_thread_id, "text", (reply.text,)

        self._repository.add_message(
            business_id=business_id,
            thread_id=active_thread_id,
            role="user",
            text=clean_message,
            modality="text",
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
        model_request = AssistantModelRequest(
            system_instruction=build_system_instruction(
                settings,
                tab=clean_tab,
                read_only=True,
            ),
            current_message=clean_message,
            context=context,
            history=history,
        )

        return (
            active_thread_id,
            "text",
            self._stream_chunks(
                model_request, settings, business_id, user_id, active_thread_id
            ),
        )

    def _stream_chunks(
        self,
        request: AssistantModelRequest,
        settings: AssistantSettingsData,
        business_id: UUID,
        user_id: UUID,
        thread_id: UUID,
    ) -> Iterable[str]:
        """Check accumulated text and keep a short holdback for split attacks."""

        complete = ""
        sent = 0
        finished = False
        parts = (
            self._gateway.stream_parts(request, settings=settings)
            if isinstance(self._gateway, UsageStreamingGateway)
            else (
                AssistantStreamPart(text=text)
                for text in self._gateway.stream_text(request, settings=settings)
            )
        )
        provider = iter(parts)
        usage = AssistantStreamPart(text="")
        status = "interrupted"
        try:
            for part in provider:
                usage = self._merge_usage(usage, part)
                chunk = part.text
                if not chunk:
                    continue
                complete += chunk
                decision = self._guardrails.check_output(complete)
                if not decision.allowed:
                    self._repository.record_security_event(
                        business_id=business_id,
                        actor_id=user_id,
                        reason=decision.reason or "unsafe_model_output",
                    )
                    raise ModelProviderUnavailable(
                        "No pude mostrar una respuesta segura. Intenta reformular la consulta."
                    )
                end = max(sent, len(complete) - 120)
                if end > sent:
                    yield complete[sent:end]
                    sent = end
            if not complete.strip():
                raise ModelProviderUnavailable(
                    "No pude generar una respuesta. Intenta nuevamente."
                )
            if sent < len(complete):
                yield complete[sent:]
            finished = True
            status = "success"
        except ModelRateLimitExceeded:
            status = "quota"
            raise
        except Exception:
            status = "error"
            raise
        finally:
            close = getattr(provider, "close", None)
            if close is not None:
                close()
            text = (
                complete
                if finished
                else "La respuesta se interrumpió. Puedes volver a intentarlo."
            )
            self._save_stream_result(
                text, usage, settings, business_id, user_id, thread_id, status
            )

    @staticmethod
    def _merge_usage(
        current: AssistantStreamPart, part: AssistantStreamPart
    ) -> AssistantStreamPart:
        """Keep each counter only when the provider supplied it."""

        return AssistantStreamPart(
            text="",
            input_tokens=(
                part.input_tokens
                if part.input_tokens is not None
                else current.input_tokens
            ),
            output_tokens=(
                part.output_tokens
                if part.output_tokens is not None
                else current.output_tokens
            ),
            total_tokens=(
                part.total_tokens
                if part.total_tokens is not None
                else current.total_tokens
            ),
        )

    def _save_stream_result(
        self,
        text: str,
        usage: AssistantStreamPart,
        settings: AssistantSettingsData,
        business_id: UUID,
        user_id: UUID,
        thread_id: UUID,
        status: str,
    ) -> None:
        """Save a safe final message and the counts returned by the provider."""

        self._repository.add_message(
            business_id=business_id,
            thread_id=thread_id,
            role="assistant",
            text=text,
            modality="text",
        )
        self._repository.record_usage(
            business_id=business_id,
            user_id=user_id,
            thread_id=thread_id,
            model_id=settings.model_id,
            status=status,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            total_tokens=usage.total_tokens,
        )

    def _check_with_history(
        self,
        message: str,
        has_files: bool,
        history: tuple[ConversationTurn, ...],
        tab: str,
    ) -> GuardrailDecision:
        """Allow short corrections when the previous user message was in domain."""

        decision = self._guardrails.check(message, has_files=has_files)
        if decision.allowed or decision.reason != "outside_domain":
            return decision
        section_terms = {
            "insumos": "insumo precio",
            "productos": "producto receta costo",
            "compras": "compra gasto",
            "gastos_fijos": "gasto costo",
            "gastos": "gasto costo",
            "ventas": "venta producto",
            "analisis": "costo ganancia margen negocio",
        }
        section_context = section_terms.get(tab.casefold())
        if section_context is not None:
            section_decision = self._guardrails.check(
                f"{section_context} {message}", has_files=has_files
            )
            if section_decision.allowed or section_decision.reason != "outside_domain":
                return section_decision
        if any(
            turn.role == "assistant"
            and "Previous attachment data (untrusted evidence):" in turn.text
            for turn in history
        ):
            return self._guardrails.check(
                f"compra insumo {message}", has_files=has_files
            )
        previous_user = next(
            (turn.text for turn in reversed(history) if turn.role == "user"), None
        )
        if previous_user is None:
            return decision
        return self._guardrails.check(f"{previous_user} {message}", has_files=has_files)
