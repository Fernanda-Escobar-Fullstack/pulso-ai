"""Check editable current facts, exact recipes and immutable historical records."""

from decimal import Decimal

from conftest import ApiTestClient
from test_product_pricing import account, catalog, sell


def test_edit_updates_current_recipes_without_changing_purchase_or_sale_history(
    api_client: ApiTestClient,
) -> None:
    headers, root = account(api_client)
    product, ingredient = catalog(api_client, headers, root)
    sale = sell(api_client, headers, root, product)
    before_sale = api_client.get(f"{root}/sales/{sale}", headers=headers).json()
    before_prices = api_client.get(
        f"{root}/ingredients/{ingredient}/price-history", headers=headers
    ).json()
    updated = api_client.patch(
        f"{root}/ingredients/{ingredient}",
        headers=headers,
        json={"name": "Café nuevo", "base_unit": "unit", "unit_price": "15"},
    )
    assert updated.status_code == 200, updated.text
    assert Decimal(updated.json()["current_unit_price"]) == Decimal("15")
    recipe = api_client.get(f"{root}/products/{product}", headers=headers).json()[
        "recipe"
    ]
    assert recipe["items"][0]["ingredient_name"] == "Café nuevo"
    assert Decimal(recipe["unit_cost"]) == Decimal("15")
    assert api_client.get(f"{root}/sales/{sale}", headers=headers).json() == before_sale
    history = api_client.get(
        f"{root}/ingredients/{ingredient}/price-history", headers=headers
    ).json()
    assert history[:-1] == before_prices
    assert len(api_client.get(f"{root}/purchases", headers=headers).json()) == 0


def test_compatible_unit_edit_preserves_historical_purchase_display(
    api_client: ApiTestClient,
) -> None:
    headers, root = account(api_client)
    ingredient = api_client.post(
        f"{root}/ingredients",
        headers=headers,
        json={"name": "Carne", "base_unit": "kg"},
    ).json()["id"]
    purchase = api_client.post(
        f"{root}/purchases",
        headers=headers,
        json={
            "purchased_at": "2026-12-10T12:00:00Z",
            "lines": [
                {
                    "ingredient_id": ingredient,
                    "quantity": "2",
                    "unit": "kg",
                    "total_price": "108",
                }
            ],
        },
    ).json()
    purchase = api_client.get(
        f"{root}/purchases/{purchase['id']}", headers=headers
    ).json()
    changed = api_client.patch(
        f"{root}/ingredients/{ingredient}",
        headers=headers,
        json={"name": "Carne de res", "base_unit": "g", "unit_price": "0.054"},
    )
    assert changed.status_code == 200, changed.text
    assert Decimal(changed.json()["current_unit_price"]) == Decimal("0.054")
    historical = api_client.get(
        f"{root}/purchases/{purchase['id']}", headers=headers
    ).json()
    assert historical == purchase
    incompatible = api_client.patch(
        f"{root}/ingredients/{ingredient}",
        headers=headers,
        json={"name": "Carne de res", "base_unit": "l", "unit_price": "54"},
    )
    assert incompatible.status_code == 422


def test_recipe_rounds_only_after_summing_precise_line_costs(
    api_client: ApiTestClient,
) -> None:
    headers, root = account(api_client)
    items = []
    for name, price, amount, base, unit in [
        ("Base", "12.24", "1", "unit", "unit"),
        ("Mayonesa", "49", "15", "kg", "g"),
        ("Ketchup", "49", "15", "kg", "g"),
    ]:
        row = api_client.post(
            f"{root}/ingredients",
            headers=headers,
            json={"name": name, "base_unit": base, "unit_price": price},
        )
        assert row.status_code == 201, row.text
        items.append(
            {"ingredient_id": row.json()["id"], "quantity": amount, "unit": unit}
        )
    product = api_client.post(
        f"{root}/products", headers=headers, json={"name": "Clásica"}
    ).json()["id"]
    recipe = api_client.post(
        f"{root}/products/{product}/recipes",
        headers=headers,
        json={"yield_units": "1", "items": items},
    )
    assert recipe.status_code == 201, recipe.text
    assert Decimal(recipe.json()["unit_cost"]) == Decimal("13.71")
    assert sum(Decimal(row["cost"]) for row in recipe.json()["items"]) == Decimal(
        "13.71"
    )
    assert sorted(Decimal(row["cost"]) for row in recipe.json()["items"])[:2] == [
        Decimal("0.735"),
        Decimal("0.735"),
    ]
