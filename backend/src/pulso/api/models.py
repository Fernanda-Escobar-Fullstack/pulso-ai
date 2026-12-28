"""Describe the AI models configured in Pulso."""

from fastapi import APIRouter, Request

from pulso.api.assistant_schemas import ModelInformationResponse
from pulso.api.dependencies import CurrentUser

router = APIRouter()


@router.get("/models", response_model=list[ModelInformationResponse])
def list_models(request: Request, user: CurrentUser) -> list[ModelInformationResponse]:
    """Return the active model, parameters, and supported modalities."""

    settings = request.app.state.settings
    return [
        ModelInformationResponse(
            id=settings.ai_model_id,
            provider=settings.ai_provider,
            active=True,
            configurable_parameters=[],
            input_modalities=["text", "image", "audio"],
            output_modalities=["text", "json"],
            supports_structured_output=True,
            supports_tool_calling=True,
            supports_streaming=True,
        )
    ]
