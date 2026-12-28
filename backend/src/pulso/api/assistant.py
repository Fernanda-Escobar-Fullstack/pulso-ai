"""Expose multimodal assistant, history, streaming, and confirmation endpoints."""

import json
from collections.abc import AsyncIterator, Iterable
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import StreamingResponse
from starlette.concurrency import iterate_in_threadpool

from pulso.api.assistant_schemas import (
    ActionResultResponse,
    AssistantMessageResponse,
    ChatThreadResponse,
    PendingActionCorrectionRequest,
    PendingActionResponse,
)
from pulso.api.dependencies import (
    AssistantActionsDependency,
    AssistantHistoryServiceDependency,
    AssistantServiceDependency,
    CurrentUser,
)
from pulso.application.assistant_guardrails import AssistantGuardrails
from pulso.application.assistant_models import AssistantFile, AssistantReplyData
from pulso.application.assistant_policy import UNSAFE_REQUEST_REPLY
from pulso.domain.exceptions import (
    InvalidBusinessData,
    ModelProviderUnavailable,
    ModelRateLimitExceeded,
)
from pulso.domain.media import (
    matches_file_signature,
    normalize_media_type,
    validate_image,
)

router = APIRouter(prefix="/businesses/{business_id}/assistant")

SUPPORTED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
SUPPORTED_AUDIO_TYPES = {
    "audio/mpeg",
    "audio/mp4",
    "audio/ogg",
    "audio/wav",
    "audio/x-wav",
    "audio/webm",
}


@router.post("/messages", response_model=None)
async def send_message(
    business_id: UUID,
    user: CurrentUser,
    service: AssistantServiceDependency,
    request: Request,
    message: Annotated[str, Form()] = "",
    tab: Annotated[str, Form()] = "general",
    thread_id: Annotated[UUID | None, Form()] = None,
    response_mode: Annotated[Literal["complete", "stream"], Form()] = "complete",
    files: Annotated[list[UploadFile], File()] = [],
) -> AssistantMessageResponse | StreamingResponse:
    """Process text, images, audio, or mixed input in either response mode."""

    validated_files = await _read_files(request, files)
    if response_mode == "stream" and service.supports_plan_stream:
        replies = service.stream_plan_reply(
            user_id=user.id,
            business_id=business_id,
            message=message,
            tab=tab,
            thread_id=thread_id,
            files=validated_files,
        )
        return StreamingResponse(
            _stream_plans(replies),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    if response_mode == "stream" and not validated_files and not _needs_plan(message):
        active_thread_id, modality, chunks = service.stream_reply(
            user_id=user.id,
            business_id=business_id,
            message=message,
            tab=tab,
            thread_id=thread_id,
        )
        return StreamingResponse(
            _stream_chunks(active_thread_id, modality, chunks),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    reply = service.reply(
        user_id=user.id,
        business_id=business_id,
        message=message,
        tab=tab,
        thread_id=thread_id,
        files=validated_files,
    )
    response = AssistantMessageResponse.from_record(reply)
    if response_mode == "stream":
        return StreamingResponse(
            _stream_response(response),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    return response


@router.get("/history", response_model=list[ChatThreadResponse])
def get_history(
    business_id: UUID,
    user: CurrentUser,
    service: AssistantHistoryServiceDependency,
) -> list[ChatThreadResponse]:
    """Return persistent conversation history for the current user."""

    threads = service.history(user_id=user.id, business_id=business_id)
    return [ChatThreadResponse.from_record(item) for item in threads]


@router.post("/actions/{action_id}/confirm", response_model=ActionResultResponse)
def confirm_action(
    business_id: UUID,
    action_id: UUID,
    user: CurrentUser,
    service: AssistantActionsDependency,
) -> ActionResultResponse:
    """Execute one preview after explicit human confirmation."""

    message, result = service.confirm_action(
        user_id=user.id,
        business_id=business_id,
        action_id=action_id,
    )
    return ActionResultResponse(message=message, result=result)


@router.post("/actions/{action_id}/cancel", response_model=PendingActionResponse)
def cancel_action(
    business_id: UUID,
    action_id: UUID,
    user: CurrentUser,
    service: AssistantActionsDependency,
) -> PendingActionResponse:
    """Cancel one preview without changing business data."""

    action = service.reject_action(
        user_id=user.id,
        business_id=business_id,
        action_id=action_id,
    )
    return PendingActionResponse.from_record(action)


@router.patch("/actions/{action_id}", response_model=PendingActionResponse)
def correct_action(
    business_id: UUID,
    action_id: UUID,
    payload: PendingActionCorrectionRequest,
    user: CurrentUser,
    service: AssistantActionsDependency,
) -> PendingActionResponse:
    """Correct extracted data while keeping the operation pending."""

    action = service.correct_action(
        user_id=user.id,
        business_id=business_id,
        action_id=action_id,
        preview=payload.preview,
    )
    return PendingActionResponse.from_record(action)


async def _read_files(
    request: Request, uploads: list[UploadFile]
) -> tuple[AssistantFile, ...]:
    """Validate file formats and sizes before saving or provider use."""

    if len(uploads) > 4:
        raise InvalidBusinessData("Puedes adjuntar hasta cuatro archivos por mensaje")
    settings = request.app.state.settings
    output: list[AssistantFile] = []
    total_bytes = 0
    for upload in uploads:
        content_type = normalize_media_type(upload.content_type or "")
        if content_type in SUPPORTED_IMAGE_TYPES:
            maximum = settings.image_max_bytes
        elif content_type in SUPPORTED_AUDIO_TYPES:
            maximum = settings.audio_max_bytes
        else:
            raise InvalidBusinessData(
                "El formato del archivo no es compatible. Envía una imagen o un audio válido"
            )
        data = await upload.read(maximum + 1)
        await upload.close()
        if len(data) > maximum:
            raise InvalidBusinessData("El archivo supera el tamaño permitido")
        if not data:
            raise InvalidBusinessData("El archivo está vacío")
        if not matches_file_signature(content_type, data):
            raise InvalidBusinessData(
                "El contenido del archivo no coincide con su formato"
            )
        if content_type in SUPPORTED_IMAGE_TYPES:
            validate_image(content_type, data)
        total_bytes += len(data)
        if total_bytes > settings.assistant_request_max_bytes:
            raise InvalidBusinessData(
                "Los archivos juntos superan el máximo permitido de 18 MB"
            )
        output.append(
            AssistantFile(
                name=upload.filename or "upload",
                content_type=content_type,
                data=data,
            )
        )
    return tuple(output)


def _needs_plan(message: str) -> bool:
    """Keep requested writes and exact calculations on the typed tool path."""

    normalized = AssistantGuardrails.normalize(message)
    words = set(normalized.split())
    return any(character.isdigit() for character in normalized) or bool(
        words
        & {
            "desactiva",
            "reactiva",
            "elimina",
            "archiva",
            "recomienda",
            "precio",
            "receta",
            "registra",
            "registrar",
            "guarda",
            "guardar",
            "anota",
            "anotar",
            "compre",
            "vendi",
            "actualiza",
            "actualizar",
            "cambia",
            "cambiar",
            "vender",
            "agrega",
            "agregar",
            "crea",
            "crear",
            "calcula",
            "calcular",
            "cuanto",
            "gano",
            "ganancia",
            "margen",
            "rentabilidad",
            "cuesta",
            "costo",
            "costos",
            "equilibrio",
            "utilidad",
            "ingresos",
            "saldo",
            "balance",
        }
    )


async def _stream_response(response: AssistantMessageResponse) -> AsyncIterator[str]:
    """Send a completed typed operation once, without simulated streaming."""

    yield f"event: result\ndata: {response.model_dump_json()}\n\n"
    yield "event: done\ndata: {}\n\n"


async def _stream_chunks(
    thread_id: UUID, modality: str, chunks: Iterable[str]
) -> AsyncIterator[str]:
    """Send real provider chunks and safe errors without blocking the event loop."""

    metadata = {"thread_id": str(thread_id), "modality": modality}
    yield f"event: metadata\ndata: {json.dumps(metadata, ensure_ascii=False)}\n\n"
    try:
        async for chunk in iterate_in_threadpool(iter(chunks)):
            yield f"event: chunk\ndata: {json.dumps({'text': chunk}, ensure_ascii=False)}\n\n"
    except (ModelProviderUnavailable, ModelRateLimitExceeded) as error:
        text = str(error)
        if "segura" in text:
            text = UNSAFE_REQUEST_REPLY
        yield f"event: error\ndata: {json.dumps({'message': text}, ensure_ascii=False)}\n\n"
        return
    except Exception:
        yield 'event: error\ndata: {"message":"La respuesta se interrumpió. Intenta nuevamente."}\n\n'
        return
    finally:
        close = getattr(chunks, "close", None)
        if close is not None:
            close()
    yield "event: done\ndata: {}\n\n"


async def _stream_plans(
    replies: Iterable[str | AssistantReplyData],
) -> AsyncIterator[str]:
    """Send real chunks and then the single final validated result."""
    try:
        async for part in iterate_in_threadpool(iter(replies)):
            if isinstance(part, str):
                yield f"event: chunk\ndata: {json.dumps({'text': part}, ensure_ascii=False)}\n\n"
            else:
                response = AssistantMessageResponse.from_record(part)
                yield f"event: result\ndata: {response.model_dump_json()}\n\n"
    except (
        ModelProviderUnavailable,
        ModelRateLimitExceeded,
        InvalidBusinessData,
    ) as error:
        yield f"event: error\ndata: {json.dumps({'message': str(error)}, ensure_ascii=False)}\n\n"
        return
    except Exception:
        yield 'event: error\ndata: {"message":"La respuesta se interrumpió. Intenta nuevamente."}\n\n'
        return
    finally:
        close = getattr(replies, "close", None)
        if close is not None:
            close()
    yield "event: done\ndata: {}\n\n"
