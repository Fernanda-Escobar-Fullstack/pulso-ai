"""Verify exact scenarios and repeatable demo loading without invented sales."""

from uuid import UUID

from conftest import ApiTestClient
from sqlalchemy import func, select
from test_product_pricing import account

from pulso.infrastructure.database.demo_kitchen_demo import seed_demo_kitchen
from pulso.infrastructure.database.models import Membership, Product, Purchase, Sale


def test_demo_is_idempotent_and_never_creates_sales(api_client: ApiTestClient) -> None:
    headers, _ = account(api_client)
    business = api_client.post(
        "/api/v1/businesses",
        headers=headers,
        json={"name": "Demo Kitchen", "currency": "BOB"},
    ).json()
    business_id = UUID(business["id"])
    with api_client.app.state.session_factory() as session:
        owner_id = session.scalar(
            select(Membership.user_id).where(Membership.business_id == business_id)
        )
        assert owner_id is not None
        first = seed_demo_kitchen(session, business_id=business_id, owner_id=owner_id)
        session.commit()
        assert first == {"purchases": 3, "recipes": 3, "expenses": 3, "sales": 0}
        second = seed_demo_kitchen(session, business_id=business_id, owner_id=owner_id)
        session.commit()
        assert all(count == 0 for count in second.values())
        assert (
            session.scalar(
                select(func.count(Sale.id)).where(Sale.business_id == business_id)
            )
            == 0
        )
        assert (
            session.scalar(
                select(func.count(Purchase.id)).where(
                    Purchase.business_id == business_id
                )
            )
            == 3
        )
        assert all(
            price is None
            for price in session.scalars(
                select(Product.sale_price).where(Product.business_id == business_id)
            )
        )
