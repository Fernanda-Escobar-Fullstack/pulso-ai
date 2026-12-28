"""Check the complete manual business management flow."""

from typing import Any

from media_samples import png_image


def _setup(client: Any) -> tuple[dict[str, str], str]:
    client.post(
        "/api/v1/auth/register",
        json={"email": "manual@example.com", "password": "strong-password-123"},
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "manual@example.com", "password": "strong-password-123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    business = client.post(
        "/api/v1/businesses",
        headers=headers,
        json={
            "name": "Panadería Manual",
            "business_type": "bakery",
            "currency": "BOB",
            "preferences": {"language": "es"},
        },
    )
    assert business.status_code == 201
    return headers, str(business.json()["id"])


def test_manual_crud_and_financial_results(api_client: Any) -> None:
    """Save purchases, recipes, sales, and expenses without an AI key."""

    headers, business_id = _setup(api_client)
    root = f"/api/v1/businesses/{business_id}"
    ingredient = api_client.post(
        f"{root}/ingredients",
        headers=headers,
        json={"name": "Chocolate", "base_unit": "g"},
    )
    ingredient_id = ingredient.json()["id"]
    photo = api_client.post(
        f"{root}/media",
        headers=headers,
        files={"file": ("cake.png", png_image(), "image/png")},
    )
    assert photo.status_code == 201
    product = api_client.post(
        f"{root}/products",
        headers=headers,
        json={"name": "Torta", "photo_id": photo.json()["id"]},
    )
    assert product.status_code == 201
    product_id = product.json()["id"]

    first_purchase = api_client.post(
        f"{root}/ingredients/{ingredient_id}/prices",
        headers=headers,
        json={
            "purchased_at": "2026-11-01T10:00:00Z",
            "supplier_note": "Proveedor A",
            "quantity": "1",
            "unit": "kg",
            "total_price": "50.00",
        },
    )
    assert first_purchase.status_code == 201
    recipe = api_client.post(
        f"{root}/products/{product_id}/recipes",
        headers=headers,
        json={
            "yield_units": "10",
            "preparation": "Mezclar y hornear.",
            "items": [{"ingredient_id": ingredient_id, "quantity": "500", "unit": "g"}],
        },
    )
    assert recipe.status_code == 201
    assert recipe.json()["total_cost"] == "25.00"
    assert recipe.json()["unit_cost"] == "2.50"

    sale = api_client.post(
        f"{root}/sales",
        headers=headers,
        json={
            "sold_at": "2026-11-10T12:00:00Z",
            "lines": [{"product_id": product_id, "units": "4", "unit_price": "10.00"}],
        },
    )
    assert sale.status_code == 201
    assert sale.json()["total_income"] == "40.00"
    expense = api_client.post(
        f"{root}/expenses",
        headers=headers,
        json={
            "category": "Alquiler",
            "cost_type": "fixed",
            "periodicity": "monthly",
            "amount": "20.00",
            "period_start": "2026-11-01",
            "period_end": "2026-11-30",
        },
    )
    assert expense.status_code == 201

    summary = api_client.get(
        f"{root}/finance/summary?period_start=2026-11-01&period_end=2026-11-30",
        headers=headers,
    )
    assert summary.status_code == 200
    assert summary.json()["income"] == "40.00"
    assert summary.json()["variable_costs"] == "10.00"
    assert summary.json()["fixed_costs"] == "20.00"
    assert summary.json()["profit"] == "10.00"

    second_purchase = api_client.post(
        f"{root}/ingredients/{ingredient_id}/prices",
        headers=headers,
        json={
            "purchased_at": "2026-11-15T10:00:00Z",
            "quantity": "1",
            "unit": "kg",
            "total_price": "60.00",
        },
    )
    assert second_purchase.status_code == 201
    history = api_client.get(
        f"{root}/ingredients/{ingredient_id}/price-history", headers=headers
    )
    impacts = api_client.get(
        f"{root}/ingredients/{ingredient_id}/cost-impacts", headers=headers
    )
    assert len(history.json()) == 2
    assert history.json()[1]["variation_percent"] == "20.00"
    assert impacts.status_code == 200
    assert impacts.json()[0]["difference"] == "0.50"

    cancelled = api_client.delete(f"{root}/sales/{sale.json()['id']}", headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"


def test_financial_tools_are_deterministic(api_client: Any) -> None:
    """Calculate margins, break-even, and simulations without Gemini."""

    headers, business_id = _setup(api_client)
    root = f"/api/v1/businesses/{business_id}/finance"
    margin = api_client.post(
        f"{root}/margin",
        headers=headers,
        json={"unit_cost": "6", "sale_price": "10", "target_margin_percent": "40"},
    )
    break_even = api_client.post(
        f"{root}/break-even",
        headers=headers,
        json={"fixed_costs": "100", "sale_price": "10", "variable_cost": "6"},
    )
    simulation = api_client.post(
        f"{root}/simulation",
        headers=headers,
        json={
            "units": "30",
            "sale_price": "10",
            "variable_cost": "6",
            "fixed_costs": "100",
        },
    )
    assert margin.json()["suggested_price"] == "10.00"
    assert break_even.json()["units"] == 25
    assert break_even.json()["sales_amount"] == "250.00"
    assert simulation.json()["profit"] == "20.00"


def test_register_ingredient_and_append_price_without_ai(api_client: Any) -> None:
    """Create an ingredient with a price and preserve later price history."""

    headers, business_id = _setup(api_client)
    root = f"/api/v1/businesses/{business_id}"
    registration = api_client.post(
        f"{root}/ingredient-registrations",
        headers=headers,
        json={
            "name": "Harina",
            "base_unit": "kg",
            "quantity": "1",
            "unit": "kg",
            "total_price": "11.00",
        },
    )
    assert registration.status_code == 201
    ingredients = api_client.get(f"{root}/ingredients", headers=headers).json()
    ingredient_id = ingredients[0]["id"]

    second_price = api_client.post(
        f"{root}/ingredients/{ingredient_id}/prices",
        headers=headers,
        json={"quantity": "1", "unit": "kg", "total_price": "30.00"},
    )
    assert second_price.status_code == 201
    history = api_client.get(
        f"{root}/ingredients/{ingredient_id}/price-history", headers=headers
    ).json()
    assert [item["unit_price"] for item in history] == ["11.0000", "30.0000"]


def test_product_image_is_optional(api_client: Any) -> None:
    """Create and edit a product without uploading an image."""

    headers, business_id = _setup(api_client)
    root = f"/api/v1/businesses/{business_id}/products"
    created = api_client.post(root, headers=headers, json={"name": "Brownie"})
    assert created.status_code == 201
    assert created.json()["photo_id"] is None

    updated = api_client.patch(
        f"{root}/{created.json()['id']}",
        headers=headers,
        json={"name": "Brownie clásico"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Brownie clásico"

    deleted = api_client.delete(f"{root}/{created.json()['id']}", headers=headers)
    assert deleted.status_code == 204
    assert api_client.get(root, headers=headers).json() == []


def test_deleting_used_ingredient_archives_it(api_client: Any) -> None:
    """Hide an ingredient without deleting its historical purchase."""

    headers, business_id = _setup(api_client)
    root = f"/api/v1/businesses/{business_id}"
    registration = api_client.post(
        f"{root}/ingredient-registrations",
        headers=headers,
        json={
            "name": "Azúcar",
            "base_unit": "kg",
            "quantity": "1",
            "unit": "kg",
            "total_price": "8.00",
        },
    )
    ingredient_id = registration.json()["lines"][0]["ingredient_id"]
    deleted = api_client.delete(f"{root}/ingredients/{ingredient_id}", headers=headers)

    assert deleted.status_code == 422
    preview = api_client.post(
        f"{root}/ingredient-lifecycle/preview",
        headers=headers,
        json={"ingredient_id": ingredient_id, "is_active": False},
    )
    confirmed = api_client.delete(
        f"{root}/ingredients/{ingredient_id}?confirmation_id={preview.json()['id']}",
        headers=headers,
    )
    assert confirmed.status_code == 204
    assert api_client.get(f"{root}/ingredients", headers=headers).json() == []
    assert api_client.get(f"{root}/purchases", headers=headers).json() == []
