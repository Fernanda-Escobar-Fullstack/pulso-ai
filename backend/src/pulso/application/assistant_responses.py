"""Validate provider output and prepare safe confirmation previews."""

import hashlib
import json
from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import ValidationError

from pulso.application.assistant_guardrails import AssistantGuardrails
from pulso.application.assistant_intent import has_sale_intent
from pulso.application.assistant_models import (
    AssistantFile,
    AssistantModelResult,
    AssistantReplyData,
    InputModality,
    PendingActionData,
)
from pulso.application.assistant_policy import (
    DESTRUCTIVE_REPLY,
    OUTSIDE_DOMAIN_REPLY,
    SAFE_EXTRACTION_KEYS,
    TOO_LONG_REPLY,
    UNSAFE_REQUEST_REPLY,
)
from pulso.application.assistant_ports import AssistantRepository
from pulso.application.assistant_tools import AssistantToolRegistry, ValidatedToolCall
from pulso.application.attachment_evidence import attachment_text, normalize_fields
from pulso.application.confirmation_text import confirmation_text
from pulso.application.ports import BusinessAccessPort
from pulso.application.write_requirements import questions_for_write
from pulso.domain.exceptions import InvalidBusinessData
from pulso.observability.events import track_tool_execution


class AssistantResponses:
    """Handle typed responses without running unconfirmed writes."""

    _access: BusinessAccessPort
    _repository: AssistantRepository
    _tools: AssistantToolRegistry
    _guardrails: AssistantGuardrails

    def _apply_plan(
        self,
        *,
        result: AssistantModelResult,
        user_id: UUID,
        business_id: UUID,
        thread_id: UUID,
        modality: InputModality,
        user_message: str = "",
        evidence_context: str = "{}",
        has_files: bool = False,
    ) -> AssistantReplyData:
        """Validate model output before any calculation or saved preview."""

        plan = result.plan
        if plan.clarification_question:
            question = plan.clarification_question
            text = (
                question
                if self._guardrails.check_output(question).allowed
                else UNSAFE_REQUEST_REPLY
            )
            return self._save_reply(
                thread_id,
                business_id,
                modality,
                text,
                transcription=plan.transcription,
                extracted_data=self._safe_extracted_data(plan.extracted_data),
                result=result,
            )
        if plan.status != "action":
            return self._answer_plan(result, user_id, business_id, thread_id, modality)

        if plan.tool_name is None or plan.tool_arguments is None:
            raise InvalidBusinessData("The model returned an incomplete action")
        if plan.tool_name == "create_sale" and not has_sale_intent(
            user_message, plan.transcription
        ):
            return self._save_reply(
                thread_id,
                business_id,
                modality,
                "La imagen o los productos no prueban una venta. ¿Quieres registrar una venta realizada? Indica los productos y cantidades.",
                transcription=plan.transcription,
                extracted_data=self._safe_extracted_data(plan.extracted_data),
                result=result,
            )
        try:
            call = self._tools.validate(plan.tool_name, plan.tool_arguments)
        except (ValidationError, InvalidBusinessData) as error:
            message = self._validation_message(error)
            return self._save_reply(
                thread_id,
                business_id,
                modality,
                message,
                transcription=plan.transcription,
                extracted_data=self._safe_extracted_data(plan.extracted_data),
                result=result,
            )
        evidence = f"{user_message} {plan.transcription or ''}"
        if has_files and plan.extracted_data:
            evidence += " " + attachment_text(plan.extracted_data, evidence_context)
        questions = questions_for_write(
            call.name, call.arguments, evidence, evidence_context
        )
        if questions:
            return self._save_reply(
                thread_id,
                business_id,
                modality,
                "\n".join(questions),
                transcription=plan.transcription,
                extracted_data=self._safe_extracted_data(plan.extracted_data),
                result=result,
            )
        if not call.requires_confirmation:
            text, calculation = self._read_tool(call, business_id)
            return self._save_reply(
                thread_id,
                business_id,
                modality,
                text,
                extracted_data=calculation,
                result=result,
            )

        self._access.require_editor(user_id=user_id, business_id=business_id)
        try:
            preview = self._repository.prepare_preview(
                business_id=business_id,
                action_type=call.name,
                preview=call.arguments,
                actor_id=user_id,
            )
        except InvalidBusinessData as error:
            return self._save_reply(
                thread_id, business_id, modality, str(error), result=result
            )
        return self._pending_reply(
            result,
            user_id,
            business_id,
            thread_id,
            modality,
            call,
            preview,
            evidence_context,
        )

    def _pending_reply(
        self,
        result: AssistantModelResult,
        user_id: UUID,
        business_id: UUID,
        thread_id: UUID,
        modality: InputModality,
        call: ValidatedToolCall,
        preview: dict[str, object],
        context: str = "{}",
    ) -> AssistantReplyData:
        """Create one owned preview and show the exact operation for review."""
        plan = result.plan
        serialized = json.dumps(preview, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(
            f"{business_id}:{user_id}:{call.name}:{serialized}".encode()
        ).hexdigest()
        pending = self._repository.create_pending_action(
            business_id=business_id,
            actor_id=user_id,
            action_type=call.name,
            preview=preview,
            idempotency_key=digest,
        )
        return self._save_reply(
            thread_id,
            business_id,
            modality,
            confirmation_text(call.name, preview, context),
            transcription=plan.transcription,
            extracted_data=self._safe_extracted_data(plan.extracted_data),
            pending_action=pending,
            result=result,
        )

    def _read_tool(
        self, call: ValidatedToolCall, business_id: UUID
    ) -> tuple[str, dict[str, object]]:
        """Use only exact backend calculations and scoped stored records."""

        with track_tool_execution(tool=call.name):
            if call.name == "quote_recipe":
                return self._repository.quote_recipe(
                    business_id=business_id, values=call.arguments
                )
            if call.name == "recommend_product_price":
                margin = call.arguments.get("target_margin")
                return self._repository.pricing_advice(
                    business_id=business_id,
                    product_id=UUID(str(call.arguments["product_id"])),
                    target_margin=None if margin is None else Decimal(str(margin)),
                )
            if call.name == "get_product_finances":
                return self._repository.product_finances(
                    business_id=business_id,
                    product_id=UUID(str(call.arguments["product_id"])),
                )
            if call.name == "get_financial_summary":
                return self._repository.financial_results(
                    business_id=business_id,
                    period_start=date.fromisoformat(
                        str(call.arguments["period_start"])
                    ),
                    period_end=date.fromisoformat(str(call.arguments["period_end"])),
                )
            return self._tools.calculate(call)

    def _answer_plan(
        self,
        result: AssistantModelResult,
        user_id: UUID,
        business_id: UUID,
        thread_id: UUID,
        modality: InputModality,
    ) -> AssistantReplyData:
        """Keep useful provider explanations while blocking unsafe content."""

        plan = result.plan
        if plan.status == "reject":
            safe_message = (
                "Esta imagen no parece estar relacionada con la administración de tu negocio gastronómico."
                if modality in {"image", "mixed"}
                else OUTSIDE_DOMAIN_REPLY
            )
            safe_extracted_data = None
        else:
            output_decision = self._guardrails.check_output(plan.message)
            if output_decision.allowed:
                safe_message = plan.message
                safe_extracted_data = self._safe_extracted_data(plan.extracted_data)
            else:
                self._repository.record_security_event(
                    business_id=business_id,
                    actor_id=user_id,
                    reason=output_decision.reason or "unsafe_model_output",
                )
                safe_message = UNSAFE_REQUEST_REPLY
                safe_extracted_data = None
        return self._save_reply(
            thread_id,
            business_id,
            modality,
            safe_message,
            transcription=plan.transcription,
            extracted_data=safe_extracted_data,
            result=result,
        )

    @staticmethod
    def _validation_message(error: ValidationError | InvalidBusinessData) -> str:
        """Ask only for the fields missing from a tool request."""

        missing_fields = [
            str(item["loc"][-1])
            for item in (error.errors() if isinstance(error, ValidationError) else [])
            if item["type"] == "missing"
        ]
        labels = {
            "base_unit": "la unidad base",
            "purchased_at": "la fecha de compra",
            "sold_at": "la fecha de venta",
            "items": "los productos o insumos y sus cantidades",
            "quantity": "la cantidad comprada",
            "unit": "la unidad de compra",
            "total_price": "el precio total",
            "ingredient_id": "el insumo",
            "product_id": "el producto",
            "unit_price": "el precio cobrado",
            "sale_price": "el precio habitual",
        }
        missing_text = ", ".join(labels.get(field, field) for field in missing_fields)
        message = (
            f"Antes de guardar necesito que me indiques {missing_text}."
            if missing_text
            else "No pude validar esos datos. Revisa la cantidad, la unidad y el precio."
        )
        return message

    def _blocked_reply(
        self,
        thread_id: UUID,
        business_id: UUID,
        user_id: UUID,
        reason: str,
    ) -> AssistantReplyData:
        """Record safe metadata and a concise blocked answer."""

        self._repository.record_security_event(
            business_id=business_id, actor_id=user_id, reason=reason
        )
        self._repository.add_message(
            business_id=business_id,
            thread_id=thread_id,
            role="user",
            text="Solicitud bloqueada por seguridad.",
            modality="text",
        )
        return self._save_reply(
            thread_id, business_id, "text", self._blocked_text(reason)
        )

    def _save_reply(
        self,
        thread_id: UUID,
        business_id: UUID,
        modality: InputModality,
        text: str,
        *,
        transcription: str | None = None,
        extracted_data: dict[str, object] | None = None,
        pending_action: PendingActionData | None = None,
        result: AssistantModelResult | None = None,
    ) -> AssistantReplyData:
        """Persist the final safe text and return public metadata."""

        clean_text = text.strip()
        if not clean_text:
            raise InvalidBusinessData("The model returned an empty response")
        safe_transcription = (
            transcription
            if transcription and self._guardrails.check_output(transcription).allowed
            else None
        )
        response_data: dict[str, object] = {
            "transcription": safe_transcription,
            "extracted_data": extracted_data,
            "pending_action_id": (
                None if pending_action is None else str(pending_action.id)
            ),
        }
        self._repository.add_message(
            business_id=business_id,
            thread_id=thread_id,
            role="assistant",
            text=clean_text,
            modality="text",
            response_data=response_data,
        )
        metadata: dict[str, object] = {}
        if result is not None:
            metadata = {
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
            }
        return AssistantReplyData(
            thread_id=thread_id,
            text=clean_text,
            modality=modality,
            transcription=safe_transcription,
            extracted_data=extracted_data,
            pending_action=pending_action,
            metadata=metadata,
        )

    @staticmethod
    def _modality(message: str, files: tuple[AssistantFile, ...]) -> InputModality:
        """Identify text, audio, image, or mixed input."""

        has_image = any(item.content_type.startswith("image/") for item in files)
        has_audio = any(item.content_type.startswith("audio/") for item in files)
        if message and files or has_image and has_audio:
            return "mixed"
        if has_image:
            return "image"
        if has_audio:
            return "audio"
        return "text"

    @staticmethod
    def _blocked_text(reason: str) -> str:
        """Return one safe Spanish response for every blocked request."""

        if reason == "destructive_request":
            return DESTRUCTIVE_REPLY
        if reason == "prompt_injection":
            return UNSAFE_REQUEST_REPLY
        if reason == "message_too_long":
            return TOO_LONG_REPLY
        return OUTSIDE_DOMAIN_REPLY

    def _safe_extracted_data(
        self, extracted_data: dict[str, object] | None
    ) -> dict[str, object] | None:
        """Filter nested attachment values before showing them to the user."""

        if extracted_data is None:
            return None
        normalized = normalize_fields(extracted_data)
        if not isinstance(normalized, dict):
            return None
        safe = {
            key: self._safe_value(value, 0)
            for key, value in normalized.items()
            if key.casefold().strip() in SAFE_EXTRACTION_KEYS
        }
        return safe or None

    def _safe_value(self, value: object, depth: int) -> object:
        """Bound nested output and remove unsafe instructions from extracted fields."""

        if depth > 3:
            return None
        if isinstance(value, str):
            return value[:500] if self._guardrails.check_output(value).allowed else None
        if isinstance(value, list):
            return [self._safe_value(item, depth + 1) for item in value[:100]]
        if isinstance(value, dict):
            return {
                key: self._safe_value(item, depth + 1)
                for key, item in value.items()
                if isinstance(key, str)
                and key.casefold().strip() in SAFE_EXTRACTION_KEYS
            }
        if isinstance(value, (int, float, bool)) or value is None:
            return value
        return None
