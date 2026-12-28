"""Require missing facts even when a model tries to invent a complete transaction."""

from collections.abc import Iterable
from datetime import datetime
from zoneinfo import ZoneInfo

from conftest import ApiTestClient
from test_product_pricing import account

from pulso.application.assistant_models import (
    AssistantModelRequest,
    AssistantModelResult,
    AssistantPlan,
    AssistantSettingsData,
)
from pulso.application.assistant_tools import ToolDefinition


class PurchaseGateway:
    calls = 0
    ingredient = ""
    wrong_date = False
    quantity = "20"
    total_price = "10"

    def generate_plan(
        self,
        request: AssistantModelRequest,
        *,
        settings: AssistantSettingsData,
        tools: tuple[ToolDefinition, ...],
    ) -> AssistantModelResult:
        self.calls += 1
        day = (
            "2025-01-01"
            if self.wrong_date
            else datetime.now(ZoneInfo("America/La_Paz")).date().isoformat()
        )
        return AssistantModelResult(
            plan=AssistantPlan(
                status="action",
                message="Compra propuesta",
                tool_name="create_purchase",
                tool_arguments={
                    "purchased_at": f"{day}T12:00:00-04:00",
                    "items": [
                        {
                            "ingredient_id": self.ingredient,
                            "ingredient_name": "Pan de hamburguesa",
                            "quantity": self.quantity,
                            "unit": "unit",
                            "total_price": self.total_price,
                        }
                    ],
                },
            )
        )

    def stream_text(
        self, request: AssistantModelRequest, *, settings: AssistantSettingsData
    ) -> Iterable[str]:
        raise AssertionError("A transaction needs a typed plan")


def test_missing_quantity_and_date_are_asked_before_any_preview(
    api_client: ApiTestClient,
) -> None:
    headers, root = account(api_client)
    bread = api_client.post(
        f"{root}/ingredients",
        headers=headers,
        json={"name": "Pan de hamburguesa", "base_unit": "unit", "unit_price": "1"},
    ).json()
    gateway = PurchaseGateway()
    gateway.ingredient = bread["id"]
    api_client.app.state.assistant_gateway = gateway
    first = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={"message": "Compré pan a 10 bolivianos"},
    ).json()
    assert "Cuántas unidades" in first["text"] and "fecha" in first["text"]
    assert first["pending_action"] is None and gateway.calls == 0
    second = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={"message": "20 unidades", "thread_id": first["thread_id"]},
    ).json()
    assert "fecha" in second["text"] and "Cuántas" not in second["text"]
    assert gateway.calls == 0
    third = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={
            "message": "Fue hoy y pagué 10 bolivianos en total",
            "thread_id": first["thread_id"],
        },
    ).json()
    assert third["pending_action"] is not None, third
    assert api_client.get(f"{root}/purchases", headers=headers).json() == []
    assert (
        api_client.post(
            f"{root}/assistant/actions/{third['pending_action']['id']}/confirm",
            headers=headers,
        ).status_code
        == 200
    )
    assert len(api_client.get(f"{root}/purchases", headers=headers).json()) == 1


def test_sale_without_details_never_reaches_provider(api_client: ApiTestClient) -> None:
    headers, root = account(api_client)
    gateway = PurchaseGateway()
    api_client.app.state.assistant_gateway = gateway
    reply = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={"message": "Vendí hamburguesas"},
    ).json()
    assert (
        "Qué producto" in reply["text"]
        and "Cuántas" in reply["text"]
        and "fecha" in reply["text"]
    )
    assert reply["pending_action"] is None and gateway.calls == 0


def test_model_cannot_replace_an_explicit_date(api_client: ApiTestClient) -> None:
    headers, root = account(api_client)
    bread = api_client.post(
        f"{root}/ingredients",
        headers=headers,
        json={"name": "Pan de hamburguesa", "base_unit": "unit", "unit_price": "1"},
    ).json()
    gateway = PurchaseGateway()
    gateway.ingredient = bread["id"]
    gateway.wrong_date = True
    api_client.app.state.assistant_gateway = gateway
    reply = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={
            "message": "Compré 20 unidades de pan hoy y pagué 10 bolivianos en total"
        },
    ).json()
    assert reply["pending_action"] is None and "confirmar la fecha" in reply["text"]
    assert api_client.get(f"{root}/purchases", headers=headers).json() == []


def test_model_cannot_invent_quantity_or_paid_price(api_client: ApiTestClient) -> None:
    headers, root = account(api_client)
    bread = api_client.post(
        f"{root}/ingredients",
        headers=headers,
        json={"name": "Pan de hamburguesa", "base_unit": "unit", "unit_price": "1"},
    ).json()
    gateway = PurchaseGateway()
    gateway.ingredient = bread["id"]
    api_client.app.state.assistant_gateway = gateway
    for quantity, price in [("99", "10"), ("20", "99")]:
        gateway.quantity, gateway.total_price = quantity, price
        reply = api_client.post(
            f"{root}/assistant/messages",
            headers=headers,
            data={
                "message": "Compré 20 unidades de pan hoy y pagué 10 bolivianos en total"
            },
        ).json()
        assert reply["pending_action"] is None and "confirmar" in reply["text"]
    assert api_client.get(f"{root}/purchases", headers=headers).json() == []
