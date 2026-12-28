"""Check exact pricing, confirmation, and immutable historical sale values."""

from decimal import Decimal
from uuid import UUID

from conftest import ApiTestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from pulso.application.assistant_models import (
    AssistantModelRequest,
    AssistantModelResult,
    AssistantPlan,
    AssistantSettingsData,
)
from pulso.application.assistant_tools import ToolDefinition
from pulso.infrastructure.database.assistant_repository import SqlAssistantRepository
from pulso.infrastructure.database.models import Product


def account(
    client: ApiTestClient, email: str = "pricing@example.com"
) -> tuple[dict[str, str], str]:
    """Create one isolated owner and business for API checks."""

    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "strong-password-123"},
    )
    assert response.status_code == 201
    login = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "strong-password-123"}
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    business = client.post(
        "/api/v1/businesses", headers=headers, json={"name": "Café", "currency": "BOB"}
    )
    assert business.status_code == 201
    return headers, f"/api/v1/businesses/{business.json()['id']}"


def catalog(
    client: ApiTestClient, headers: dict[str, str], root: str
) -> tuple[str, str]:
    """Build a product with a complete recipe using Spanish legacy units."""

    ingredient = client.post(
        f"{root}/ingredient-registrations",
        headers=headers,
        json={
            "name": "Café",
            "base_unit": "unidades",
            "quantity": "1",
            "unit": "unidad",
            "total_price": "13",
            "purchased_at": "2026-11-01T10:00:00Z",
        },
    )
    assert ingredient.status_code == 201
    ingredient_id = ingredient.json()["lines"][0]["ingredient_id"]
    product = client.post(
        f"{root}/products",
        headers=headers,
        json={"name": "Capuchino", "sale_price": "14"},
    )
    assert product.status_code == 201
    product_id = str(product.json()["id"])
    recipe = client.post(
        f"{root}/products/{product_id}/recipes",
        headers=headers,
        json={
            "yield_units": "1",
            "preparation": "Preparar café.",
            "items": [
                {"ingredient_id": ingredient_id, "quantity": "1", "unit": "unidades"}
            ],
        },
    )
    assert recipe.status_code == 201
    assert recipe.json()["items"][0]["unit"] == "unit"
    return product_id, str(ingredient_id)


def sell(
    client: ApiTestClient,
    headers: dict[str, str],
    root: str,
    product_id: str,
    price: str | None = None,
) -> str:
    """Store the actual charged price and exact production cost."""

    response = client.post(
        f"{root}/sales",
        headers=headers,
        json={
            "sold_at": "2026-11-10T10:00:00Z",
            "lines": [{"product_id": product_id, "units": "10", "unit_price": price}],
        },
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def test_price_and_cost_changes_preserve_old_sales(api_client: ApiTestClient) -> None:
    """Keep original revenue and cost after changing both current catalog prices."""

    headers, root = account(api_client)
    product_id, ingredient_id = catalog(api_client, headers, root)
    old_sale_id = sell(api_client, headers, root, product_id)
    updated = api_client.patch(
        f"{root}/products/{product_id}",
        headers=headers,
        json={"name": "Capuchino", "sale_price": "16"},
    )
    assert updated.status_code == 200
    assert Decimal(updated.json()["gross_profit"]) == Decimal("3")
    price = api_client.post(
        f"{root}/ingredients/{ingredient_id}/prices",
        headers=headers,
        json={
            "quantity": "1",
            "unit": "unidad",
            "total_price": "15",
            "purchased_at": "2026-11-15T10:00:00Z",
        },
    )
    assert price.status_code == 201
    old_sale = api_client.get(f"{root}/sales/{old_sale_id}", headers=headers).json()
    assert Decimal(old_sale["lines"][0]["unit_price"]) == Decimal("14")
    assert Decimal(old_sale["lines"][0]["unit_cost"]) == Decimal("13")
    default_id = sell(api_client, headers, root, product_id)
    special_id = sell(api_client, headers, root, product_id, "17")
    default = api_client.get(f"{root}/sales/{default_id}", headers=headers).json()
    special = api_client.get(f"{root}/sales/{special_id}", headers=headers).json()
    assert Decimal(default["lines"][0]["unit_price"]) == Decimal("16")
    assert Decimal(special["lines"][0]["unit_price"]) == Decimal("17")
    product = api_client.get(f"{root}/products/{product_id}", headers=headers).json()
    assert Decimal(product["sale_price"]) == Decimal("16")
    assert Decimal(product["gross_profit"]) == Decimal("1")
    assert Decimal(product["gross_margin_percent"]) == Decimal("6.25")
    impacts = api_client.get(
        f"{root}/ingredients/{ingredient_id}/cost-impacts", headers=headers
    )
    assert impacts.status_code == 200
    assert Decimal(impacts.json()[0]["previous_gross_profit"]) == Decimal("3")
    assert Decimal(impacts.json()[0]["current_gross_profit"]) == Decimal("1")


def test_edit_sale_keeps_its_cost_snapshot(api_client: ApiTestClient) -> None:
    """Editing the date or quantity must not silently use current production costs."""

    headers, root = account(api_client)
    product_id, ingredient_id = catalog(api_client, headers, root)
    sale_id = sell(api_client, headers, root, product_id)
    api_client.post(
        f"{root}/ingredients/{ingredient_id}/prices",
        headers=headers,
        json={
            "quantity": "1",
            "unit": "unit",
            "total_price": "20",
            "purchased_at": "2026-11-15T10:00:00Z",
        },
    )
    edited = api_client.patch(
        f"{root}/sales/{sale_id}",
        headers=headers,
        json={
            "sold_at": "2026-11-11T10:00:00Z",
            "lines": [{"product_id": product_id, "units": "11"}],
        },
    )
    assert edited.status_code == 200, edited.text
    assert Decimal(edited.json()["lines"][0]["unit_cost"]) == Decimal("13")
    assert Decimal(edited.json()["lines"][0]["unit_price"]) == Decimal("14")


def test_missing_prices_and_exact_quote(api_client: ApiTestClient) -> None:
    """Do not treat missing ingredient costs or product prices as zero."""

    headers, root = account(api_client)
    product_id, _ = catalog(api_client, headers, root)
    quote = api_client.post(
        f"{root}/sales/quote",
        headers=headers,
        json={
            "sold_at": "2026-11-10T10:00:00Z",
            "lines": [{"product_id": product_id, "units": "0.3", "unit_price": "0.1"}],
        },
    )
    assert quote.status_code == 200
    assert quote.json()["total_income"] == "0.03"
    updated = api_client.patch(
        f"{root}/products/{product_id}",
        headers=headers,
        json={"name": "Capuchino", "sale_price": None},
    )
    assert updated.json()["sale_price"] is None
    response = api_client.post(
        f"{root}/sales",
        headers=headers,
        json={
            "sold_at": "2026-11-10T10:00:00Z",
            "lines": [{"product_id": product_id, "units": "1"}],
        },
    )
    assert response.status_code == 422
    legacy = api_client.post(
        f"{root}/products", headers=headers, json={"name": "Sin receta"}
    ).json()
    assert legacy["sale_price"] is None
    assert legacy["gross_profit"] is None
    assert legacy["gross_margin_percent"] is None


class PriceGateway:
    """Return a controlled price proposal or exact financial query."""

    def __init__(self, product_id: str) -> None:
        self.product_id = product_id

    def generate_plan(
        self,
        request: AssistantModelRequest,
        *,
        settings: AssistantSettingsData,
        tools: tuple[ToolDefinition, ...],
    ) -> AssistantModelResult:
        reading = "cuánto" in request.current_message.casefold()
        return AssistantModelResult(
            plan=AssistantPlan(
                status="action",
                message="Revisa el precio." if not reading else "Consultando.",
                tool_name="get_product_finances" if reading else "set_product_price",
                tool_arguments=(
                    {"product_id": self.product_id}
                    if reading
                    else {"product_id": self.product_id, "sale_price": "16"}
                ),
            )
        )


def test_chat_price_change_requires_confirmation_and_allows_correction(
    api_client: ApiTestClient,
) -> None:
    """Changing the proposal does not write the product until confirmed."""

    headers, root = account(api_client)
    product_id, _ = catalog(api_client, headers, root)
    api_client.app.state.assistant_gateway = PriceGateway(product_id)
    message = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={"message": "Quiero vender el capuchino a 16 bolivianos"},
    )
    assert message.status_code == 200, message.text
    action = message.json()["pending_action"]
    assert Decimal(
        api_client.get(f"{root}/products/{product_id}", headers=headers).json()[
            "sale_price"
        ]
    ) == Decimal("14")
    history = api_client.get(f"{root}/assistant/history", headers=headers).json()
    assert history[0]["messages"][-1]["pending_action"]["id"] == action["id"]
    corrected = api_client.patch(
        f"{root}/assistant/actions/{action['id']}",
        headers=headers,
        json={"preview": {"product_id": product_id, "sale_price": "18"}},
    )
    assert corrected.status_code == 200
    confirmed = api_client.post(
        f"{root}/assistant/actions/{action['id']}/confirm", headers=headers
    )
    assert confirmed.status_code == 200
    assert Decimal(
        api_client.get(f"{root}/products/{product_id}", headers=headers).json()[
            "sale_price"
        ]
    ) == Decimal("18")
    repeat = api_client.post(
        f"{root}/assistant/actions/{action['id']}/confirm", headers=headers
    )
    assert repeat.status_code == 200
    financial = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={"message": "¿Cuánto gano con mi capuchino?"},
    )
    assert financial.status_code == 200
    assert "5.00" in financial.json()["text"]
    assert "bruta" in financial.json()["text"]
    proposal = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={"message": "Quiero volver a vender el capuchino a 16 bolivianos"},
    )
    assert proposal.json()["pending_action"]["status"] == "pending"
    assert proposal.json()["pending_action"]["id"] != action["id"]
    history = api_client.get(f"{root}/assistant/history", headers=headers).json()
    original = next(
        thread for thread in history if thread["id"] == message.json()["thread_id"]
    )
    assert original["messages"][1]["pending_action"] is None


def test_foreign_product_cannot_be_priced_or_quoted(api_client: ApiTestClient) -> None:
    """Keep both manual and confirmed model actions inside their business."""

    owner, root = account(api_client)
    product_id, _ = catalog(api_client, owner, root)
    other, other_root = account(api_client, "other-pricing@example.com")
    update = api_client.patch(
        f"{other_root}/products/{product_id}",
        headers=other,
        json={"name": "Capuchino", "sale_price": "1"},
    )
    assert update.status_code == 404
    quote = api_client.post(
        f"{other_root}/sales/quote",
        headers=other,
        json={
            "sold_at": "2026-11-10T10:00:00Z",
            "lines": [{"product_id": product_id, "units": "1", "unit_price": "1"}],
        },
    )
    assert quote.status_code == 404
    api_client.app.state.assistant_gateway = PriceGateway(product_id)
    reply = api_client.post(
        f"{other_root}/assistant/messages",
        headers=other,
        data={"message": "Cambia el precio de mi producto"},
    )
    pending = reply.json()["pending_action"]
    confirm = api_client.post(
        f"{other_root}/assistant/actions/{pending['id']}/confirm", headers=other
    )
    assert confirm.status_code == 404
    assert Decimal(
        api_client.get(f"{root}/products/{product_id}", headers=owner).json()[
            "sale_price"
        ]
    ) == Decimal("14")


def test_financial_read_uses_scoped_stored_data(api_client: ApiTestClient) -> None:
    """Expose exact costs without leaking private records to another business."""

    headers, root = account(api_client)
    product_id, _ = catalog(api_client, headers, root)
    with Session(api_client.app.state.engine) as session:
        product = session.scalar(select(Product).where(Product.id == UUID(product_id)))
        assert product is not None
        text, values = SqlAssistantRepository(session).product_finances(
            business_id=product.business_id, product_id=product.id
        )
        assert values["gross_profit"] == "1.00"
        assert "operativos" in text


def test_renaming_product_keeps_price_and_missing_costs_stay_unknown(
    api_client: ApiTestClient,
) -> None:
    """Editing a name must not clear a saved price or hide incomplete ingredient costs."""

    headers, root = account(api_client)
    product_id, _ = catalog(api_client, headers, root)
    renamed = api_client.patch(
        f"{root}/products/{product_id}", headers=headers, json={"name": "Café grande"}
    )
    assert renamed.status_code == 200
    assert Decimal(renamed.json()["sale_price"]) == Decimal("14")
    ingredient = api_client.post(
        f"{root}/ingredients",
        headers=headers,
        json={"name": "Leche", "base_unit": "ml"},
    ).json()
    recipe = api_client.post(
        f"{root}/products/{product_id}/recipes",
        headers=headers,
        json={
            "yield_units": "1",
            "preparation": "Añadir leche.",
            "items": [
                {"ingredient_id": ingredient["id"], "quantity": "100", "unit": "ml"}
            ],
        },
    )
    assert recipe.status_code == 201
    product = api_client.get(f"{root}/products/{product_id}", headers=headers).json()
    assert product["recipe"]["missing_prices"] == ["Leche"]
    assert product["recipe"]["unit_cost"] is None
    assert product["gross_profit"] is None
    assert product["gross_margin_percent"] is None
