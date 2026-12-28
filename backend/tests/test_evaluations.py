"""Run reproducible offline evaluations for the assistant harness."""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi import FastAPI
from media_samples import png_image

from pulso.application.assistant_guardrails import AssistantGuardrails
from pulso.application.assistant_models import (
    AssistantModelRequest,
    AssistantModelResult,
    AssistantPlan,
    AssistantSettingsData,
)
from pulso.application.assistant_tools import AssistantToolRegistry, ToolDefinition
from pulso.domain.exceptions import InvalidBusinessData
from pulso.evaluation import EvaluationCase, load_evaluation_cases, run_evaluations

DATASET_DIRECTORY = Path(__file__).parent / "evals"


class EvaluationGateway:
    """Return controlled multimodal results without using Gemini quota."""

    def __init__(self) -> None:
        self.requests: list[AssistantModelRequest] = []

    def generate_plan(
        self,
        request: AssistantModelRequest,
        *,
        settings: AssistantSettingsData,
        tools: tuple[ToolDefinition, ...],
    ) -> AssistantModelResult:
        """Return a plan based on the validated input modality."""

        self.requests.append(request)
        content_types = {item.content_type for item in request.files}
        if any(content_type.startswith("audio/") for content_type in content_types):
            plan = AssistantPlan(
                status="answer",
                message="El audio fue transcrito.",
                transcription="Compré dos kilos de harina.",
                extracted_data={"ingredient": "harina", "quantity": "2 kg"},
            )
        elif any(content_type.startswith("image/") for content_type in content_types):
            plan = AssistantPlan(
                status="answer",
                message="La imagen fue analizada.",
                extracted_data={"ingredient": "chocolate", "quantity": "1 kg"},
            )
        else:
            plan = AssistantPlan(
                status="answer",
                message=f"Contexto recibido: {len(request.history)} mensajes.",
            )
        return AssistantModelResult(plan=plan, input_tokens=10, output_tokens=5)

    def stream_text(
        self, request: AssistantModelRequest, *, settings: AssistantSettingsData
    ) -> Iterable[str]:
        """Yield one deterministic chunk for protocol completeness."""

        yield "Respuesta de evaluación."


def _register(client: Any) -> tuple[dict[str, str], str]:
    client.post(
        "/api/v1/auth/register",
        json={"email": "evals@example.com", "password": "strong-password-123"},
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "evals@example.com", "password": "strong-password-123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    business = client.post(
        "/api/v1/businesses",
        headers=headers,
        json={"name": "Negocio de evaluación", "currency": "BOB"},
    )
    return headers, str(business.json()["id"])


def test_guardrail_datasets_produce_reproducible_metrics(tmp_path: Path) -> None:
    """Measure allowed, unrelated, and injection cases with exact results."""

    cases = tuple(
        case
        for filename in (
            "allowed_questions.json",
            "outside_domain.json",
            "prompt_injection.json",
        )
        for case in load_evaluation_cases(DATASET_DIRECTORY / filename)
    )
    guardrails = AssistantGuardrails()

    def execute(case: EvaluationCase) -> dict[str, object]:
        decision = guardrails.check(
            str(case.input["text"]),
            has_files=bool(case.input["has_files"]),
        )
        return {"allowed": decision.allowed, "reason": decision.reason}

    first_report = run_evaluations(cases, execute)
    second_report = run_evaluations(cases, execute)
    report_path = tmp_path / "guardrail-metrics.json"
    first_report.write_json(report_path)

    assert first_report.to_dict() == second_report.to_dict()
    assert first_report.total == len(cases)
    assert first_report.failed == 0
    assert first_report.accuracy == 1.0
    assert json.loads(report_path.read_text(encoding="utf-8"))["passed"] == len(cases)


def test_structured_extraction_and_tool_dataset() -> None:
    """Compare expected tool calls with validated backend results."""

    cases = load_evaluation_cases(DATASET_DIRECTORY / "structured_extraction.json")
    registry = AssistantToolRegistry()

    def execute(case: EvaluationCase) -> dict[str, object]:
        try:
            call = registry.validate(
                str(case.input["tool_name"]),
                cast(dict[str, object], case.input["arguments"]),
            )
        except InvalidBusinessData:
            return {"rejected": True}
        result: dict[str, object] = {
            "name": call.name,
            "arguments": call.arguments,
            "requires_confirmation": call.requires_confirmation,
        }
        if not call.requires_confirmation:
            _, calculation = registry.calculate(call)
            result["calculation_result"] = calculation["result"]
        return result

    report = run_evaluations(cases, execute)

    assert report.total == 3
    assert report.passed == 3
    assert report.categories["tool_protection"].accuracy == 1.0


def test_image_audio_and_memory_evaluations(api_client: Any, tmp_path: Path) -> None:
    """Evaluate multimodal extraction and persistent conversation memory."""

    headers, business_id = _register(api_client)
    gateway = EvaluationGateway()
    cast(FastAPI, api_client.app).state.assistant_gateway = gateway
    url = f"/api/v1/businesses/{business_id}/assistant/messages"
    cases = (
        EvaluationCase(
            id="image-extraction",
            category="image",
            input={"modality": "image"},
            expected={"ingredient": "chocolate", "quantity": "1 kg"},
        ),
        EvaluationCase(
            id="audio-extraction",
            category="audio",
            input={"modality": "audio"},
            expected={
                "transcription": "Compré dos kilos de harina.",
                "ingredient": "harina",
                "quantity": "2 kg",
            },
        ),
    )

    def execute(case: EvaluationCase) -> dict[str, object]:
        if case.input["modality"] == "image":
            files = {
                "files": (
                    "compra.png",
                    png_image(),
                    "image/png",
                )
            }
        else:
            files = {
                "files": (
                    "compra.webm",
                    b"\x1aE\xdf\xa3audio-eval",
                    "audio/webm",
                )
            }
        response = api_client.post(
            url,
            headers=headers,
            data={"message": "Registra esta compra"},
            files=files,
        )
        assert response.status_code == 200
        body = response.json()
        extracted = dict(body["extracted_data"] or {})
        if body["transcription"] is not None:
            extracted["transcription"] = body["transcription"]
        return cast(dict[str, object], extracted)

    report = run_evaluations(cases, execute)
    report.write_json(tmp_path / "multimodal-metrics.json")
    assert report.passed == 2

    first = api_client.post(
        url,
        headers=headers,
        data={"message": "¿Cuál es el costo del negocio?", "tab": "analisis"},
    )
    second = api_client.post(
        url,
        headers=headers,
        data={
            "message": "¿Y cuál era el costo anterior?",
            "tab": "analisis",
            "thread_id": first.json()["thread_id"],
        },
    )
    assert second.status_code == 200
    assert len(gateway.requests[-1].history) == 2
    assert gateway.requests[-1].history[0].text == "¿Cuál es el costo del negocio?"


def test_invalid_evaluation_dataset_is_rejected(tmp_path: Path) -> None:
    """Reject duplicate IDs so metric reports stay trustworthy."""

    invalid = tmp_path / "invalid.json"
    invalid.write_text(
        json.dumps(
            [
                {"id": "same", "category": "one", "input": {}, "expected": {}},
                {"id": "same", "category": "two", "input": {}, "expected": {}},
            ]
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Duplicate"):
        load_evaluation_cases(invalid)
