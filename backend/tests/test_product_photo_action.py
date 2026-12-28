"""A chat photo change remains pending until its owner confirms."""

from conftest import ApiTestClient
from media_samples import png_image
from test_product_pricing import account

from pulso.application.assistant_models import (
    AssistantModelRequest,
    AssistantModelResult,
    AssistantPlan,
    AssistantSettingsData,
)
from pulso.application.assistant_tools import ToolDefinition


class PhotoGateway:
    def __init__(self, product: str, photo: str) -> None:
        self.product, self.photo = product, photo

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
                message="Cambiar foto",
                tool_name="set_product_photo",
                tool_arguments={"product_id": self.product, "photo_id": self.photo},
            )
        )


def test_photo_change_preserves_product_until_confirmation(
    api_client: ApiTestClient,
) -> None:
    headers, root = account(api_client)
    product = api_client.post(
        f"{root}/products",
        headers=headers,
        json={"name": "Hamburguesa", "sale_price": "20"},
    ).json()
    photo = api_client.post(
        f"{root}/media",
        headers=headers,
        files={"file": ("burger.png", png_image(), "image/png")},
    ).json()
    api_client.app.state.assistant_gateway = PhotoGateway(product["id"], photo["id"])
    response = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={"message": "Cambia la foto de mi producto hamburguesa"},
    )
    assert response.status_code == 200, response.text
    pending = response.json()["pending_action"]
    assert pending is not None, response.text
    before = api_client.get(f"{root}/products", headers=headers).json()[0]
    assert before["photo_id"] is None
    confirmation = api_client.post(
        f"{root}/assistant/actions/{pending['id']}/confirm", headers=headers
    )
    assert confirmation.status_code == 200, confirmation.text
    after = api_client.get(f"{root}/products", headers=headers).json()[0]
    assert after["photo_id"] == photo["id"] and after["sale_price"] == "20.00"
