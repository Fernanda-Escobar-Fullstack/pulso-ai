"""A reference price preview explains the cost impact without storing the price."""

import json
from datetime import datetime
from zoneinfo import ZoneInfo

from conftest import ApiTestClient
from test_multimodal_transactions import products
from test_product_pricing import account

from pulso.application.assistant_models import (
    AssistantModelRequest,
    AssistantModelResult,
    AssistantPlan,
    AssistantSettingsData,
)
from pulso.application.assistant_tools import ToolDefinition
from pulso.application.confirmation_text import confirmation_text


class PriceGateway:
    def generate_plan(
        self,
        request: AssistantModelRequest,
        *,
        settings: AssistantSettingsData,
        tools: tuple[ToolDefinition, ...],
    ) -> AssistantModelResult:
        ingredient = next(
            row
            for row in json.loads(request.context)["ingredients"]
            if row["name"] == "Pan"
        )
        return AssistantModelResult(
            plan=AssistantPlan(
                status="action",
                message="Revisar",
                tool_name="record_ingredient_price",
                tool_arguments={
                    "ingredient_id": ingredient["id"],
                    "ingredient_name": "Pan",
                    "quantity": "1",
                    "unit": "unit",
                    "total_price": "2",
                    "purchased_at": datetime.now(
                        ZoneInfo("America/La_Paz")
                    ).isoformat(),
                },
            )
        )


def test_price_preview_lists_affected_products_and_cancellation_keeps_original_price(
    api_client: ApiTestClient,
) -> None:
    headers, root = account(api_client)
    products(api_client, headers, root)
    before = api_client.get(f"{root}/ingredients", headers=headers).json()
    before_products = api_client.get(f"{root}/products", headers=headers).json()
    api_client.app.state.assistant_gateway = PriceGateway()
    response = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={
            "message": "Cambia el precio del pan a 2 bolivianos por unidad desde hoy"
        },
    ).json()
    assert response["pending_action"] is not None, response
    for name in ["Hamburguesa Clásica", "Cheeseburger", "Bacon Burger"]:
        assert name in response["text"]
    assert "Bs 1.00 → Bs 2.00" in response["text"]
    assert api_client.get(f"{root}/ingredients", headers=headers).json() == before
    assert (
        api_client.post(
            f"{root}/assistant/actions/{response['pending_action']['id']}/cancel",
            headers=headers,
        ).status_code
        == 200
    )
    assert api_client.get(f"{root}/ingredients", headers=headers).json() == before
    assert api_client.get(f"{root}/products", headers=headers).json() == before_products


def test_demo_kitchen_price_projection_adds_one_boliviano_per_burger() -> None:
    projected: list[dict[str, object]] = []
    context = {
        "ingredients": [{"id": "pan", "name": "Pan de hamburguesa", "unit": "unit"}],
        "products": projected,
    }
    for name, cost, rest in [
        ("Hamburguesa Clásica", "13.71", "12.71"),
        ("Cheeseburger", "14.91", "13.91"),
        ("Bacon Burger", "16.87", "15.87"),
    ]:
        projected.append(
            {
                "name": name,
                "recipe": {
                    "unit_cost": cost,
                    "yield_units": "1",
                    "items": [
                        {
                            "ingredient": "Pan de hamburguesa",
                            "quantity": "1",
                            "unit": "unit",
                            "cost": "1",
                        },
                        {
                            "ingredient": "Otros insumos registrados",
                            "quantity": "1",
                            "unit": "unit",
                            "cost": rest,
                        },
                    ],
                },
            }
        )
    text = confirmation_text(
        "record_ingredient_price",
        {"ingredient_id": "pan", "quantity": "1", "unit": "unit", "total_price": "2"},
        json.dumps(context),
    )
    for pair in ["13.71 → Bs 14.71", "14.91 → Bs 15.91", "16.87 → Bs 17.87"]:
        assert pair in text
