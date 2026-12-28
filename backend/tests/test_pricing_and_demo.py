"""Verify exact scenarios and repeatable demo loading without invented sales."""

from decimal import Decimal
from uuid import UUID

from conftest import ApiTestClient
from test_product_pricing import account, catalog

from pulso.infrastructure.database.pricing import price_scenarios


def test_price_scenarios_use_stored_cost(api_client: ApiTestClient) -> None:
    headers, root = account(api_client)
    product, _ = catalog(api_client, headers, root)
    with api_client.app.state.session_factory() as session:
        message, data = price_scenarios(
            session, UUID(root.rsplit("/", 1)[1]), UUID(product), Decimal("40")
        )
        assert data["production_cost"] == "13.00"
        assert data["scenarios"] == [
            {
                "gross_margin_percent": "40.01",
                "sale_price": "21.67",
                "gross_profit": "8.67",
                "markup_percent": "66.69",
            }
        ]
        assert "alquiler" in message and "No guardé" in message
    assert (
        api_client.get(f"{root}/products/{product}", headers=headers).json()[
            "sale_price"
        ]
        == "14.00"
    )


def test_draft_product_and_recipe_are_atomic_and_confirmed_once(
    api_client: ApiTestClient,
) -> None:
    from test_plan_streaming import PlanGateway

    from pulso.application.assistant_models import (
        AssistantModelRequest,
        AssistantModelResult,
        AssistantPlan,
        AssistantSettingsData,
    )
    from pulso.application.assistant_tools import ToolDefinition

    headers, root = account(api_client)
    _, ingredient = catalog(api_client, headers, root)

    class DraftGateway(PlanGateway):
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
                    message="Propuesta de producto",
                    tool_name="create_product_with_recipe",
                    tool_arguments={
                        "name": "Producto nuevo",
                        "sale_price": "20",
                        "yield_units": "1",
                        "preparation": "Preparar una porción",
                        "items": [
                            {
                                "ingredient_id": ingredient,
                                "quantity": "1",
                                "unit": "unit",
                            }
                        ],
                    },
                )
            )

    api_client.app.state.assistant_gateway = DraftGateway()
    response = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={"message": "Quiero crear un producto nuevo con su receta"},
    )
    assert response.status_code == 200
    action = response.json()["pending_action"]
    assert action["preview"]["unit_cost"] == "13.00"
    assert len(api_client.get(f"{root}/products", headers=headers).json()) == 1
    endpoint = f"{root}/assistant/actions/{action['id']}/confirm"
    assert api_client.post(endpoint, headers=headers).status_code == 200
    assert api_client.post(endpoint, headers=headers).status_code == 200
    products = api_client.get(f"{root}/products", headers=headers).json()
    assert len(products) == 2
    product = next(row for row in products if row["name"] == "Producto nuevo")
    assert product["recipe"]["unit_cost"] == "13.00"
    assert product["sale_price"] == "20.00"
