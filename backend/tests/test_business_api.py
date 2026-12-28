"""Check business roles and isolation through the REST API."""

from fastapi.testclient import TestClient


def create_account_and_token(client: TestClient, email: str) -> str:
    """Register an account and return its access token."""

    registered = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "strong-password-123"},
    )
    assert registered.status_code == 201
    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "strong-password-123"},
    )
    assert logged_in.status_code == 200
    return str(logged_in.json()["access_token"])


def create_business(client: TestClient, token: str, name: str) -> str:
    """Create a business and return its identifier."""

    response = client.post(
        "/api/v1/businesses",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": name, "currency": "BOB"},
    )
    assert response.status_code == 201
    return str(response.json()["id"])


def test_business_and_ingredient_rest_operations(api_client: TestClient) -> None:
    """Create, read, update, and delete business resources."""

    token = create_account_and_token(api_client, "owner@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    business_id = create_business(api_client, token, "Bakery")

    listed = api_client.get("/api/v1/businesses", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    created = api_client.post(
        f"/api/v1/businesses/{business_id}/ingredients",
        headers=headers,
        json={"name": "Flour", "base_unit": "kg"},
    )
    assert created.status_code == 201
    ingredient_id = created.json()["id"]

    duplicate = api_client.post(
        f"/api/v1/businesses/{business_id}/ingredients",
        headers=headers,
        json={"name": "Flour", "base_unit": "kg"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "resource_conflict"

    fetched = api_client.get(
        f"/api/v1/businesses/{business_id}/ingredients/{ingredient_id}",
        headers=headers,
    )
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Flour"

    changed = api_client.patch(
        f"/api/v1/businesses/{business_id}/ingredients/{ingredient_id}",
        headers=headers,
        json={"name": "Wheat flour"},
    )
    assert changed.status_code == 200
    assert changed.json()["name"] == "Wheat flour"

    preview = api_client.post(
        f"/api/v1/businesses/{business_id}/ingredient-lifecycle/preview",
        headers=headers,
        json={"ingredient_id": ingredient_id, "is_active": False},
    )
    confirmation_id = preview.json()["id"]
    deleted = api_client.delete(
        f"/api/v1/businesses/{business_id}/ingredients/{ingredient_id}?confirmation_id={confirmation_id}",
        headers=headers,
    )
    assert deleted.status_code == 204


def test_expense_rest_operations(api_client: TestClient) -> None:
    """Create, read, update, and delete a business expense."""

    token = create_account_and_token(api_client, "finance@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    business_id = create_business(api_client, token, "Finance Bakery")
    url = f"/api/v1/businesses/{business_id}/expenses"

    created = api_client.post(
        url,
        headers=headers,
        json={
            "category": "Rent",
            "amount": "1250.50",
            "period_start": "2026-11-01",
            "period_end": "2026-11-30",
        },
    )
    assert created.status_code == 201
    expense_id = created.json()["id"]

    listed = api_client.get(url, headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    changed = api_client.patch(
        f"{url}/{expense_id}",
        headers=headers,
        json={"amount": "1200.00"},
    )
    assert changed.status_code == 200
    assert changed.json()["amount"] == "1200.00"

    deleted = api_client.delete(f"{url}/{expense_id}", headers=headers)
    assert deleted.status_code == 204


def test_business_data_is_hidden_from_other_accounts(api_client: TestClient) -> None:
    """Prevent one account from reading another business's records."""

    owner_token = create_account_and_token(api_client, "first@example.com")
    other_token = create_account_and_token(api_client, "second@example.com")
    first_business = create_business(api_client, owner_token, "First Bakery")
    second_business = create_business(api_client, other_token, "Second Bakery")
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}

    created = api_client.post(
        f"/api/v1/businesses/{first_business}/ingredients",
        headers=owner_headers,
        json={"name": "Salt", "base_unit": "kg"},
    )
    ingredient_id = created.json()["id"]

    denied_business = api_client.get(
        f"/api/v1/businesses/{first_business}",
        headers=other_headers,
    )
    assert denied_business.status_code == 403

    hidden_record = api_client.get(
        f"/api/v1/businesses/{second_business}/ingredients/{ingredient_id}",
        headers=other_headers,
    )
    assert hidden_record.status_code == 404


def test_owner_admin_and_member_permissions(api_client: TestClient) -> None:
    """Give administrators edit access and members read-only access."""

    owner_token = create_account_and_token(api_client, "owner@example.com")
    admin_token = create_account_and_token(api_client, "admin@example.com")
    member_token = create_account_and_token(api_client, "member@example.com")
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    member_headers = {"Authorization": f"Bearer {member_token}"}
    business_id = create_business(api_client, owner_token, "Role Bakery")
    members_url = f"/api/v1/businesses/{business_id}/members"

    added_admin = api_client.post(
        members_url,
        headers=owner_headers,
        json={"email": "admin@example.com", "role": "admin"},
    )
    assert added_admin.status_code == 201

    added_member = api_client.post(
        members_url,
        headers=owner_headers,
        json={"email": "member@example.com", "role": "member"},
    )
    assert added_member.status_code == 201
    member_id = added_member.json()["user_id"]

    ingredient_url = f"/api/v1/businesses/{business_id}/ingredients"
    admin_create = api_client.post(
        ingredient_url,
        headers=admin_headers,
        json={"name": "Butter", "base_unit": "kg"},
    )
    assert admin_create.status_code == 201

    member_read = api_client.get(ingredient_url, headers=member_headers)
    assert member_read.status_code == 200
    assert len(member_read.json()) == 1

    member_write = api_client.post(
        ingredient_url,
        headers=member_headers,
        json={"name": "Sugar", "base_unit": "kg"},
    )
    assert member_write.status_code == 403

    admin_member_management = api_client.post(
        members_url,
        headers=admin_headers,
        json={"email": "owner@example.com", "role": "member"},
    )
    assert admin_member_management.status_code == 403

    changed_role = api_client.patch(
        f"{members_url}/{member_id}",
        headers=owner_headers,
        json={"role": "admin"},
    )
    assert changed_role.status_code == 200
    assert changed_role.json()["role"] == "admin"

    removed = api_client.delete(f"{members_url}/{member_id}", headers=owner_headers)
    assert removed.status_code == 204


def test_business_openapi_contains_protected_routes(api_client: TestClient) -> None:
    """List the versioned API and bearer authentication in OpenAPI."""

    response = api_client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert "/api/v1/auth/login" in schema["paths"]
    assert "/api/v1/businesses/{business_id}/ingredients" in schema["paths"]
    assert "HTTPBearer" in schema["components"]["securitySchemes"]
