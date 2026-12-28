"""Keep current costs honest and historical sales unchanged after archival."""

from conftest import ApiTestClient
from test_product_pricing import account, catalog, sell


def test_archive_restore_preview_and_history(api_client: ApiTestClient) -> None:
    headers, root = account(api_client)
    product, ingredient = catalog(api_client, headers, root)
    sale = sell(api_client, headers, root, product)
    before = api_client.get(f"{root}/sales/{sale}", headers=headers).json()
    preview = api_client.post(
        f"{root}/ingredient-lifecycle/preview",
        headers=headers,
        json={"ingredient_id": ingredient, "is_active": False},
    )
    assert preview.status_code == 200, preview.text
    action = preview.json()
    assert action["preview"]["affected_products"] == ["Capuchino"]
    assert api_client.get(f"{root}/ingredients", headers=headers).json()
    confirm = f"{root}/assistant/actions/{action['id']}/confirm"
    assert api_client.post(confirm, headers=headers).status_code == 200
    assert api_client.post(confirm, headers=headers).status_code == 200
    product_data = api_client.get(f"{root}/products/{product}", headers=headers).json()
    assert product_data["recipe"]["unit_cost"] is None
    assert product_data["gross_profit"] is None
    assert product_data["recipe"]["missing_prices"] == ["Café"]
    assert api_client.get(f"{root}/sales/{sale}", headers=headers).json() == before
    duplicate = api_client.post(
        f"{root}/ingredients",
        headers=headers,
        json={"name": "café", "base_unit": "unit"},
    )
    assert duplicate.status_code == 409
    assert "reactiv" in duplicate.text
    archived = api_client.get(
        f"{root}/ingredient-lifecycle/archived", headers=headers
    ).json()
    assert archived[0]["id"] == ingredient
    restore = api_client.post(
        f"{root}/ingredient-lifecycle/preview",
        headers=headers,
        json={"ingredient_id": ingredient, "is_active": True},
    ).json()
    assert (
        api_client.post(
            f"{root}/assistant/actions/{restore['id']}/confirm", headers=headers
        ).status_code
        == 200
    )
    assert (
        api_client.get(f"{root}/products/{product}", headers=headers).json()["recipe"][
            "unit_cost"
        ]
        == "13.00"
    )
    outsider, _ = account(api_client, "other-lifecycle@example.com")
    assert (
        api_client.get(
            f"{root}/ingredient-lifecycle/archived", headers=outsider
        ).status_code
        == 403
    )
    assert (
        api_client.post(
            f"{root}/ingredient-lifecycle/preview",
            headers=outsider,
            json={"ingredient_id": ingredient, "is_active": False},
        ).status_code
        == 403
    )
