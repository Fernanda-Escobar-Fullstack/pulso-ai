"""Reject unreviewed writes, changed payloads and repeated manual submissions."""

from conftest import ApiTestClient
from test_product_pricing import account


def test_manual_receipt_is_bound_and_single_use(api_client: ApiTestClient) -> None:
    headers, root = account(api_client)
    path = f"{root}/ingredients"
    data = {"name": "Tocino", "base_unit": "kg"}
    denied = api_client.post(path, headers=headers, json=data, skip_confirmation=True)
    assert denied.status_code == 422
    preview = api_client.post(
        f"{root}/manual-actions/preview",
        headers=headers,
        json={"method": "POST", "path": path.removeprefix("/api/v1"), "payload": data},
    )
    assert preview.status_code == 200
    confirmed = {**headers, "X-Pulso-Confirmation": preview.json()["confirmation_id"]}
    changed = api_client.post(
        path, headers=confirmed, json={**data, "name": "Otro"}, skip_confirmation=True
    )
    assert changed.status_code == 422
    assert (
        api_client.post(
            path, headers=confirmed, json=data, skip_confirmation=True
        ).status_code
        == 201
    )
    repeated = api_client.post(
        path, headers=confirmed, json=data, skip_confirmation=True
    )
    assert repeated.status_code == 409
    assert len(api_client.get(path, headers=headers).json()) == 1
    other, _ = account(api_client, "manual-other@example.com")
    assert (
        api_client.post(
            path,
            headers={
                **other,
                "X-Pulso-Confirmation": preview.json()["confirmation_id"],
            },
            json=data,
            skip_confirmation=True,
        ).status_code
        == 403
    )
