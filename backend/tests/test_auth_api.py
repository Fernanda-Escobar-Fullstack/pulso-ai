"""Check login, permissions, and business data protection."""

from uuid import UUID

from fastapi.testclient import TestClient


def register(
    client: TestClient, email: str, business: str = "My Bakery"
) -> tuple[str, str]:
    # This helper makes one user and returns a valid login token.
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "A_safe_password_123!",
        },
    )
    assert response.status_code == 201, response.text
    login = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "A_safe_password_123!"}
    )
    assert login.status_code == 200, login.text
    token = str(login.json()["access_token"])
    created_business = client.post(
        "/api/v1/businesses",
        headers=auth(token),
        json={"name": business, "currency": "BOB"},
    )
    assert created_business.status_code == 201, created_business.text
    return token, str(created_business.json()["id"])


def auth(token: str) -> dict[str, str]:
    # Send the token to a protected endpoint.
    return {"Authorization": f"Bearer {token}"}


def test_register_login_and_me(client: TestClient) -> None:
    token, business_id = register(client, "OWNER@EXAMPLE.COM")
    response = client.get("/api/v1/auth/me", headers=auth(token))
    assert response.status_code == 200
    assert response.json()["email"] == "owner@example.com"
    businesses = client.get("/api/v1/businesses", headers=auth(token))
    assert businesses.json()[0]["id"] == business_id
    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.get("/api/v1/auth/me", headers=auth("wrong.token.here")).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/register",
            json={
                "email": "owner@example.com",
                "password": "A_safe_password_123!",
                "business_name": "Other",
            },
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "owner@example.com", "password": "incorrect_password"},
        ).status_code
        == 401
    )


def test_logout_revokes_access_token(client: TestClient) -> None:
    token, _ = register(client, "password@example.com")
    response = client.post(
        "/api/v1/auth/logout",
        headers=auth(token),
    )
    assert response.status_code == 204
    # The revoked token must not work after logout.
    assert client.get("/api/v1/auth/me", headers=auth(token)).status_code == 401
    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "password@example.com", "password": "A_safe_password_123!"},
    )
    assert new_login.status_code == 200


def test_businesses_are_private(client: TestClient) -> None:
    alice_token, alice_business = register(client, "alice@example.com", "Alice Shop")
    bob_token, bob_business = register(client, "bob@example.com", "Bob Shop")
    assert alice_business != bob_business

    # Alice can see her own business, but not Bob's business.
    assert (
        client.get(
            f"/api/v1/businesses/{alice_business}", headers=auth(alice_token)
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/businesses/{bob_business}", headers=auth(alice_token)
        ).status_code
        == 403
    )
    visible = client.get("/api/v1/businesses", headers=auth(alice_token)).json()
    assert [item["id"] for item in visible] == [alice_business]

    # Bob cannot create ingredients inside Alice's business.
    denied = client.post(
        f"/api/v1/businesses/{alice_business}/ingredients",
        json={"name": "Milk", "base_unit": "l"},
        headers=auth(bob_token),
    )
    assert denied.status_code == 403

    # Alice may create and read her own ingredient.
    created = client.post(
        f"/api/v1/businesses/{alice_business}/ingredients",
        json={"name": "Milk", "base_unit": "l"},
        headers=auth(alice_token),
    )
    assert created.status_code == 201, created.text
    ingredient_id: str = created.json()["id"]
    assert UUID(ingredient_id)
    assert (
        client.get(
            f"/api/v1/businesses/{alice_business}/ingredients",
            headers=auth(alice_token),
        ).json()[0]["name"]
        == "Milk"
    )
    assert (
        client.get(
            f"/api/v1/businesses/{alice_business}/ingredients/{ingredient_id}",
            headers=auth(bob_token),
        ).status_code
        == 403
    )

    preview = client.post(
        f"/api/v1/businesses/{alice_business}/ingredient-lifecycle/preview",
        headers=auth(alice_token),
        json={"ingredient_id": ingredient_id, "is_active": False},
    )
    confirmation_id = preview.json()["id"]
    # Archive the ingredient; it is hidden without deleting its history.
    assert (
        client.delete(
            f"/api/v1/businesses/{alice_business}/ingredients/{ingredient_id}?confirmation_id={confirmation_id}",
            headers=auth(alice_token),
        ).status_code
        == 204
    )
    assert (
        client.get(
            f"/api/v1/businesses/{alice_business}/ingredients",
            headers=auth(alice_token),
        ).json()
        == []
    )


def test_member_cannot_write_and_owner_controls_roles(client: TestClient) -> None:
    owner_token, business_id = register(client, "boss@example.com")
    employee_token, _ = register(client, "worker@example.com")
    other_id = client.get("/api/v1/auth/me", headers=auth(employee_token)).json()["id"]
    added = client.post(
        f"/api/v1/businesses/{business_id}/members",
        headers=auth(owner_token),
        json={"email": "worker@example.com", "role": "member"},
    )
    assert added.status_code == 201, added.text
    assert (
        client.get(
            f"/api/v1/businesses/{business_id}/ingredients",
            headers=auth(employee_token),
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/businesses/{business_id}/ingredients",
            headers=auth(employee_token),
            json={"name": "Rice", "base_unit": "kg"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/businesses/{business_id}",
            headers=auth(employee_token),
            json={"name": "Hacked", "currency": "BOB"},
        ).status_code
        == 403
    )

    owner_id = client.get("/api/v1/auth/me", headers=auth(owner_token)).json()["id"]
    # A business must always have at least one owner.
    demote_owner = client.patch(
        f"/api/v1/businesses/{business_id}/members/{owner_id}",
        headers=auth(owner_token),
        json={"role": "member"},
    )
    assert demote_owner.status_code == 422
    # Only the owner can change permissions.
    assert (
        client.patch(
            f"/api/v1/businesses/{business_id}/members/{other_id}",
            headers=auth(employee_token),
            json={"role": "admin"},
        ).status_code
        == 403
    )
    promoted = client.patch(
        f"/api/v1/businesses/{business_id}/members/{other_id}",
        headers=auth(owner_token),
        json={"role": "admin"},
    )
    assert promoted.status_code == 200
    now_allowed = client.post(
        f"/api/v1/businesses/{business_id}/ingredients",
        headers=auth(employee_token),
        json={"name": "Rice", "base_unit": "kg"},
    )
    assert now_allowed.status_code == 201, now_allowed.text
    assert (
        client.delete(
            f"/api/v1/businesses/{business_id}/members/{other_id}",
            headers=auth(owner_token),
        ).status_code
        == 204
    )
    assert (
        client.get(
            f"/api/v1/businesses/{business_id}/ingredients",
            headers=auth(employee_token),
        ).status_code
        == 403
    )


def test_validation_and_request_id(client: TestClient) -> None:
    # A very short password is not accepted.
    weak = client.post(
        "/api/v1/auth/register",
        json={
            "email": "weak@example.com",
            "password": "short",
            "business_name": "Bakery",
        },
    )
    assert weak.status_code == 422
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert UUID(health.headers["X-Request-ID"])
    assert client.get("/openapi.json").status_code == 200
