"""Verify genuine partial delivery and identical transaction guards in both modes."""

from collections.abc import Iterable
from uuid import UUID

from conftest import ApiTestClient
from test_product_pricing import account, catalog

from pulso.application.assistant_models import (
    AssistantModelRequest,
    AssistantModelResult,
    AssistantPlan,
    AssistantPlanChunk,
    AssistantSettingsData,
)
from pulso.application.assistant_tools import ToolDefinition
from pulso.infrastructure.partial_plan import answer_prefix


class PlanGateway:
    """Expose whether the caller consumed a chunk before the provider completed."""

    finished = False
    sale_product: str | None = None
    public_text = "Revisemos los costos de tu negocio. " * 8

    def generate_plan(
        self,
        request: AssistantModelRequest,
        *,
        settings: AssistantSettingsData,
        tools: tuple[ToolDefinition, ...],
    ) -> AssistantModelResult:
        if self.sale_product:
            plan = AssistantPlan(
                status="action",
                message="Propuesta de venta",
                tool_name="create_sale",
                tool_arguments={
                    "items": [{"product_id": self.sale_product, "units": "4"}]
                },
            )
        else:
            plan = AssistantPlan(status="answer", message=self.public_text)
        return AssistantModelResult(
            plan=plan, input_tokens=20, output_tokens=12, total_tokens=32
        )

    def stream_plan(
        self,
        request: AssistantModelRequest,
        *,
        settings: AssistantSettingsData,
        tools: tuple[ToolDefinition, ...],
    ) -> Iterable[AssistantPlanChunk]:
        if not self.sale_product:
            yield AssistantPlanChunk(text=self.public_text)
        self.finished = True
        yield AssistantPlanChunk(
            result=self.generate_plan(request, settings=settings, tools=tools)
        )

    def stream_text(
        self, request: AssistantModelRequest, *, settings: AssistantSettingsData
    ) -> Iterable[str]:
        raise AssertionError("The production route must use the typed stream")


def test_plan_stream_delivers_before_provider_finishes(
    api_client: ApiTestClient,
) -> None:
    from starlette.requests import Request

    from pulso.api.dependencies import get_assistant_service
    from pulso.infrastructure.rate_limit import InMemoryAssistantRateLimiter

    headers, root = account(api_client)
    gateway = PlanGateway()
    gateway.public_text = "Hola."
    api_client.app.state.assistant_gateway = gateway
    token = headers["Authorization"].split()[1]
    from pulso.api.dependencies import get_auth_service

    factory = api_client.app.state.session_factory
    with factory() as session:
        request = Request({"type": "http", "app": api_client.app})
        user = get_auth_service(request, session).authenticate(token)
        service = get_assistant_service(
            request,
            session,
            gateway,
            InMemoryAssistantRateLimiter(request_limit=30, window_seconds=60),
        )
        chunks = iter(
            service.stream_plan_reply(
                user_id=user.id,
                business_id=UUID(root.rsplit("/", 1)[1]),
                message="Hola, ayúdame con mi negocio",
                tab="general",
                thread_id=None,
            )
        )
        first = next(chunks)
        assert isinstance(first, str) and first
        assert not gateway.finished
        remaining = list(chunks)
        assert gateway.finished and remaining
    usage = api_client.get(f"{root}/ai-usage", headers=headers).json()
    assert usage["total_tokens"] == 32
    outsider, _ = account(api_client, "stream-outsider@example.com")
    denied = api_client.post(
        f"{root}/assistant/messages",
        headers=outsider,
        data={"message": "Hola, ayúdame con mi negocio", "response_mode": "stream"},
    )
    assert denied.status_code == 403


def test_photo_alone_cannot_prepare_sale_in_either_mode(
    api_client: ApiTestClient,
) -> None:
    from media_samples import png_image

    headers, root = account(api_client)
    product, _ = catalog(api_client, headers, root)
    gateway = PlanGateway()
    gateway.sale_product = product
    api_client.app.state.assistant_gateway = gateway
    for mode in ["complete", "stream"]:
        response = api_client.post(
            f"{root}/assistant/messages",
            headers=headers,
            data={"message": "Mira esta foto de hamburguesas", "response_mode": mode},
            files={"files": ("food.png", png_image(), "image/png")},
        )
        assert response.status_code == 200
        assert "no prueban una venta" in response.text
        assert '"pending_action":null' in response.text
    assert api_client.get(f"{root}/sales", headers=headers).json() == []


def test_partial_json_only_exposes_public_answer() -> None:
    assert answer_prefix('{"status":"action","message":"Guardado') == ""
    assert answer_prefix('{"status":"answer","message":"Hola\\nnego') == "Hola\nnego"
    assert answer_prefix('{"status":"answer","message":"Hola\\u00') == "Hola"
    assert (
        answer_prefix('{"status":"answer","message":"Hola","tool_name":"secret"}')
        == "Hola"
    )


def test_retry_timing_uses_only_provider_retry_info() -> None:
    from google.genai import errors

    from pulso.infrastructure.gemini_retry import rate_limit_error

    error = errors.ClientError(
        429,
        {
            "error": {
                "message": "private provider text",
                "details": [
                    {
                        "@type": "type.googleapis.com/google.rpc.RetryInfo",
                        "retryDelay": "12.4s",
                    }
                ],
            }
        },
    )
    public = rate_limit_error(error)
    assert public.retry_after_seconds == 13
    assert "13 segundos" in str(public) and "private" not in str(public)
    assert rate_limit_error(errors.ClientError(429, {})).retry_after_seconds is None


def test_sale_intent_rejects_questions_negations_and_photos() -> None:
    from pulso.application.assistant_intent import has_sale_intent

    assert not has_sale_intent("Mira estas cuatro hamburguesas")
    assert not has_sale_intent("¿Cuántas hamburguesas vendí?")
    assert not has_sale_intent("No registres la venta de cuatro hamburguesas")
    assert not has_sale_intent("Si vendo cuatro hamburguesas, ¿cuánto gano?")
    assert has_sale_intent("Vendí cuatro hamburguesas")
    assert has_sale_intent("Registra esta comanda")
    assert has_sale_intent("", "Vendí cuatro hamburguesas")


def test_singular_and_plural_sale_commands_have_identical_intent() -> None:
    from pulso.application.assistant_intent import has_sale_intent
    from pulso.application.transaction_context import transaction_kind

    for phrase in [
        "Registra esto como venta",
        "Registra esto como ventas",
        "Registra estas ventas",
        "Anota estas ventas",
        "Guarda estas ventas",
        "Registrar ventas",
    ]:
        assert has_sale_intent(phrase), phrase
        assert transaction_kind(phrase) == "sale", phrase
    for phrase in [
        "No registres estas ventas",
        "Sin registrar ventas",
        "¿Cuántas ventas hice?",
        "Mira la foto de mis productos",
    ]:
        assert not has_sale_intent(phrase), phrase


class ReceiptGateway(PlanGateway):
    """Extract the same complete receipt regardless of singular or plural wording."""

    def generate_plan(
        self,
        request: AssistantModelRequest,
        *,
        settings: AssistantSettingsData,
        tools: tuple[ToolDefinition, ...],
    ) -> AssistantModelResult:
        return AssistantModelResult(
            plan=AssistantPlan(
                status="action",
                message="Revisa la comanda",
                tool_name="create_sale",
                tool_arguments={
                    "sold_at": "2026-12-13T12:00:00-04:00",
                    "items": [
                        {
                            "product_id": self.sale_product,
                            "units": "2",
                            "unit_price": "14",
                        }
                    ],
                },
                extracted_data={
                    "date": "2026-12-13",
                    "items": [
                        {
                            "product": "Capuchino",
                            "quantity": "2",
                            "unit": "unit",
                            "unit_price": "14",
                        }
                    ],
                },
            )
        )


def test_receipt_with_sale_or_sales_only_prepares_confirmation(
    api_client: ApiTestClient,
) -> None:
    from media_samples import png_image

    headers, root = account(api_client)
    product, _ = catalog(api_client, headers, root)
    gateway = ReceiptGateway()
    gateway.sale_product = product
    api_client.app.state.assistant_gateway = gateway
    for mode in ["complete", "stream"]:
        for wording in ["Registra esto como venta", "Registra esto como ventas"]:
            response = api_client.post(
                f"{root}/assistant/messages",
                headers=headers,
                data={"message": wording, "response_mode": mode},
                files={"files": ("comanda.png", png_image(), "image/png")},
            )
            assert response.status_code == 200, response.text
            assert "no prueban una venta" not in response.text
            if mode == "complete":
                assert response.json()["pending_action"] is not None, response.text
            else:
                assert '"status":"pending"' in response.text, response.text
    assert api_client.get(f"{root}/sales", headers=headers).json() == []


def test_action_stream_only_exposes_safe_progress_message() -> None:
    assert (
        answer_prefix('{"status":"action","message":"Estoy revisan') == "Estoy revisan"
    )
    assert answer_prefix('{"status":"action","message":"Ya guardé tus ventas"}') == ""
    assert (
        answer_prefix(
            '{"status":"action","message":"Estoy revisando los datos para preparar la confirmación.","tool_arguments_json":"private"}'
        )
        == "Estoy revisando los datos para preparar la confirmación."
    )
