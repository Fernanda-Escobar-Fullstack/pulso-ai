"""Check the owner's exact catalog without replacing historical transactions."""

from decimal import Decimal
from uuid import UUID

from conftest import ApiTestClient
from sqlalchemy import select
from test_product_pricing import account

from pulso.infrastructure.database.demo_kitchen_catalog import (
    EXPECTED_COSTS,
    INGREDIENTS,
    reconcile_demo_kitchen,
)
from pulso.infrastructure.database.models import Membership, RecipeVersion


def test_exact_catalog_is_repeatable_scoped_and_preserves_purchases(
    api_client: ApiTestClient,
) -> None:
    headers, _ = account(api_client)
    created = api_client.post(
        "/api/v1/businesses",
        headers=headers,
        json={"name": "Demo Kitchen", "currency": "BOB"},
    ).json()
    business = UUID(created["id"])
    root = f"/api/v1/businesses/{business}"
    ingredient = api_client.post(
        f"{root}/ingredients",
        headers=headers,
        json={"name": "Carne molida", "base_unit": "kg", "unit_price": "45"},
    ).json()
    purchase = api_client.post(
        f"{root}/purchases",
        headers=headers,
        json={
            "purchased_at": "2026-12-10T12:00:00Z",
            "lines": [
                {
                    "ingredient_id": ingredient["id"],
                    "quantity": "2",
                    "unit": "kg",
                    "total_price": "90",
                }
            ],
        },
    ).json()
    before = api_client.get(
        f"{root}/purchases/{purchase['id']}", headers=headers
    ).json()
    with api_client.app.state.session_factory() as session:
        owner = session.scalar(
            select(Membership.user_id).where(Membership.business_id == business)
        )
        assert owner is not None
        result = reconcile_demo_kitchen(session, business_id=business, owner_id=owner)
        session.commit()
        assert result["recipes_versioned"] == 3
        versions = len(
            list(
                session.scalars(
                    select(RecipeVersion).where(RecipeVersion.business_id == business)
                )
            )
        )
        second = reconcile_demo_kitchen(session, business_id=business, owner_id=owner)
        session.commit()
        assert not any(second.values())
        assert (
            len(
                list(
                    session.scalars(
                        select(RecipeVersion).where(
                            RecipeVersion.business_id == business
                        )
                    )
                )
            )
            == versions
        )
    catalog = api_client.get(f"{root}/ingredients", headers=headers).json()
    assert len(catalog) == 11
    assert {row["name"]: Decimal(row["current_unit_price"]) for row in catalog} == {
        name: Decimal(price) for name, _, price in INGREDIENTS
    }
    assert (
        next(row for row in catalog if row["name"] == "Carne molida de res")["id"]
        == ingredient["id"]
    )
    products = api_client.get(f"{root}/products", headers=headers).json()
    assert {
        row["name"]: Decimal(row["recipe"]["unit_cost"]) for row in products
    } == EXPECTED_COSTS
    assert all(row["sale_price"] is None for row in products)
    assert api_client.get(f"{root}/sales", headers=headers).json() == []
    assert (
        api_client.get(f"{root}/purchases/{purchase['id']}", headers=headers).json()
        == before
    )
