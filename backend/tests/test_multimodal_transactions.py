"""Realistic receipt fields and audio facts survive validation and clarification."""

from collections.abc import Iterable

import pytest
from conftest import ApiTestClient
from media_samples import png_image
from test_product_pricing import account

from pulso.application.assistant_models import (
    AssistantModelRequest,
    AssistantModelResult,
    AssistantPlan,
    AssistantPlanChunk,
    AssistantSettingsData,
)
from pulso.application.assistant_tools import ToolDefinition


class ReceiptFactsGateway:
    def __init__(self, products: list[str], *, missing_date: bool = False) -> None:
        self.products = products
        self.missing_date = missing_date
        self.calls = 0
        self.finished = False

    def generate_plan(
        self,
        request: AssistantModelRequest,
        *,
        settings: AssistantSettingsData,
        tools: tuple[ToolDefinition, ...],
    ) -> AssistantModelResult:
        self.calls += 1
        facts: dict[str, object] = {
            "sold_at": None if self.missing_date else "2026-12-13",
            "items": [
                {"product_name": name, "units": units, "unit_price": price}
                for name, units, price in zip(
                    ["Hamburguesa Clásica", "Cheeseburger", "Bacon Burger"],
                    [2, 1, 1],
                    [20, 26, 30],
                )
            ],
        }
        return AssistantModelResult(
            plan=AssistantPlan(
                status="action",
                message="Estoy revisando los datos para preparar la confirmación.",
                tool_name="create_sale",
                tool_arguments={
                    "sold_at": "2026-12-13T12:00:00-04:00",
                    "items": [
                        {"product_id": product, "units": units, "unit_price": price}
                        for product, units, price in zip(
                            self.products, [2, 1, 1], [20, 26, 30]
                        )
                    ],
                },
                extracted_data=facts,
                transcription=(
                    "Registra estas ventas: dos hamburguesas clásicas a veinte bolivianos, un cheeseburger a veintiséis y un bacon burger a treinta."
                    if request.files
                    and request.files[0].content_type.startswith("audio/")
                    else None
                ),
            )
        )

    def stream_plan(
        self,
        request: AssistantModelRequest,
        *,
        settings: AssistantSettingsData,
        tools: tuple[ToolDefinition, ...],
    ) -> Iterable[AssistantPlanChunk]:
        yield AssistantPlanChunk(text="Estoy revisando ")
        self.finished = True
        yield AssistantPlanChunk(
            result=self.generate_plan(request, settings=settings, tools=tools)
        )


def products(client: ApiTestClient, headers: dict[str, str], root: str) -> list[str]:
    ingredient = client.post(
        f"{root}/ingredients",
        headers=headers,
        json={"name": "Pan", "base_unit": "unit", "unit_price": "1"},
    ).json()["id"]
    ids = []
    for name, price in [
        ("Hamburguesa Clásica", "20"),
        ("Cheeseburger", "26"),
        ("Bacon Burger", "30"),
    ]:
        product = client.post(
            f"{root}/products",
            headers=headers,
            json={"name": name, "sale_price": price},
        ).json()["id"]
        recipe = client.post(
            f"{root}/products/{product}/recipes",
            headers=headers,
            json={
                "yield_units": "1",
                "items": [
                    {"ingredient_id": ingredient, "quantity": "1", "unit": "unit"}
                ],
            },
        )
        assert recipe.status_code == 201, recipe.text
        ids.append(product)
    return ids


@pytest.mark.parametrize("audio", [False, True])
def test_complete_receipt_or_audio_previews_then_confirms_once(
    api_client: ApiTestClient, audio: bool
) -> None:
    headers, root = account(api_client)
    gateway = ReceiptFactsGateway(products(api_client, headers, root))
    api_client.app.state.assistant_gateway = gateway
    media = (
        ("voice.wav", b"RIFF0000WAVEaudio-test", "audio/wav")
        if audio
        else ("receipt.png", png_image(), "image/png")
    )
    reply = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={"message": "Registra esto como ventas"},
        files={"files": media},
    ).json()
    assert reply["pending_action"] is not None, reply
    assert all(
        text in reply["text"]
        for text in [
            "13 de diciembre de 2026",
            "Hamburguesa Clásica",
            "Cheeseburger",
            "Bacon Burger",
            "96.00",
        ]
    )
    assert reply["extracted_data"]["date"] == "2026-12-13"
    assert reply["extracted_data"]["items"][0]["product"] == "Hamburguesa Clásica"
    assert api_client.get(f"{root}/sales", headers=headers).json() == []
    for _ in range(2):
        confirmed = api_client.post(
            f"{root}/assistant/actions/{reply['pending_action']['id']}/confirm",
            headers=headers,
        )
        assert confirmed.status_code == 200, confirmed.text
    sales = api_client.get(f"{root}/sales", headers=headers).json()
    assert len(sales) == 1 and sales[0]["total_income"] == "96.00"


def test_followup_keeps_observed_names_units_prices_and_asks_only_date(
    api_client: ApiTestClient,
) -> None:
    headers, root = account(api_client)
    gateway = ReceiptFactsGateway(
        products(api_client, headers, root), missing_date=True
    )
    api_client.app.state.assistant_gateway = gateway
    first = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={"message": "Registra esto como ventas"},
        files={"files": ("receipt.png", png_image(), "image/png")},
    ).json()
    assert first["pending_action"] is None and "fecha" in first["text"]
    assert "Qué producto" not in first["text"] and "Cuántas" not in first["text"]
    second = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={"message": "El 13/12/2026", "thread_id": first["thread_id"]},
    ).json()
    assert second["pending_action"] is not None, second
    assert gateway.calls == 2
