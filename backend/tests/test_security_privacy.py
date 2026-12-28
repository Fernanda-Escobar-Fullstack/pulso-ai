"""Verify privacy, file safety, and business access boundaries."""

from collections.abc import Iterable
from pathlib import Path
from typing import Any, cast

from fastapi import FastAPI
from media_samples import png_image
from pydantic import SecretStr

from pulso.application.assistant_models import (
    AssistantModelRequest,
    AssistantModelResult,
    AssistantPlan,
    AssistantSettingsData,
)
from pulso.application.assistant_tools import ToolDefinition
from pulso.core.config import Settings


class SafeGateway:
    """Avoid external model calls during security tests."""

    def generate_plan(
        self,
        request: AssistantModelRequest,
        *,
        settings: AssistantSettingsData,
        tools: tuple[ToolDefinition, ...],
    ) -> AssistantModelResult:
        return AssistantModelResult(
            plan=AssistantPlan(
                status="answer", message="Archivo recibido de forma segura."
            )
        )

    def stream_text(
        self, request: AssistantModelRequest, *, settings: AssistantSettingsData
    ) -> Iterable[str]:
        yield "Respuesta segura."


def _account(client: Any, email: str) -> tuple[dict[str, str], str]:
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "strong-password-123"},
    )
    assert registered.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "strong-password-123"},
    )
    return {
        "Authorization": f"Bearer {login.json()['access_token']}"
    }, registered.json()["id"]


def _business(client: Any, headers: dict[str, str], name: str) -> str:
    response = client.post(
        "/api/v1/businesses",
        headers=headers,
        json={"name": name, "currency": "BOB"},
    )
    assert response.status_code == 201
    return str(response.json()["id"])


def test_protected_endpoints_require_authentication(api_client: Any) -> None:
    """Reject requests that do not include an active session token."""

    paths = (
        "/api/v1/businesses",
        "/api/v1/models",
        "/api/v1/businesses/00000000-0000-0000-0000-000000000001/ingredients",
        "/api/v1/businesses/00000000-0000-0000-0000-000000000001/assistant/history",
        "/api/v1/businesses/00000000-0000-0000-0000-000000000001/admin/assistant/settings",
    )
    for path in paths:
        response = api_client.get(path)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "http_401"


def test_every_business_area_rejects_cross_business_access(api_client: Any) -> None:
    """Protect manual, assistant, financial, and administrative records."""

    alice_headers, _ = _account(api_client, "privacy-alice@example.com")
    bob_headers, _ = _account(api_client, "privacy-bob@example.com")
    alice_business = _business(api_client, alice_headers, "Negocio de Alice")
    bob_business = _business(api_client, bob_headers, "Negocio de Bob")
    assert alice_business != bob_business

    paths = (
        f"/api/v1/businesses/{bob_business}",
        f"/api/v1/businesses/{bob_business}/ingredients",
        f"/api/v1/businesses/{bob_business}/purchases",
        f"/api/v1/businesses/{bob_business}/products",
        f"/api/v1/businesses/{bob_business}/expenses",
        f"/api/v1/businesses/{bob_business}/sales",
        f"/api/v1/businesses/{bob_business}/assistant/history",
        f"/api/v1/businesses/{bob_business}/admin/assistant/settings",
        (
            f"/api/v1/businesses/{bob_business}/finance/summary?period_start=2026-11-01&period_end=2026-11-30"
        ),
    )
    for path in paths:
        response = api_client.get(path, headers=alice_headers)
        assert response.status_code == 403
        assert "Negocio de Bob" not in response.text

    media = api_client.post(
        f"/api/v1/businesses/{bob_business}/media",
        headers=alice_headers,
        files={"file": ("private.png", png_image(), "image/png")},
    )
    assert media.status_code == 403


def test_only_owner_can_change_assistant_administration(api_client: Any) -> None:
    """Allow a member to read records but not change protected AI settings."""

    owner_headers, _ = _account(api_client, "admin-owner@example.com")
    member_headers, member_id = _account(api_client, "admin-member@example.com")
    business_id = _business(api_client, owner_headers, "Administración privada")
    added = api_client.post(
        f"/api/v1/businesses/{business_id}/members",
        headers=owner_headers,
        json={"email": "admin-member@example.com", "role": "member"},
    )
    assert added.status_code == 201
    assert added.json()["user_id"] == member_id

    admin_root = f"/api/v1/businesses/{business_id}/admin/assistant"
    assert (
        api_client.get(f"{admin_root}/settings", headers=member_headers).status_code
        == 403
    )
    assert (
        api_client.get(
            f"{admin_root}/effective-prompt", headers=member_headers
        ).status_code
        == 404
    )
    changed = api_client.patch(
        f"{admin_root}/settings",
        headers=member_headers,
        json={"system_prompt": "Somos una hamburguesería."},
    )
    assert (
        api_client.patch(
            f"{admin_root}/model-config", headers=owner_headers, json={}
        ).status_code
        == 404
    )
    assert changed.status_code == 403
    assert (
        api_client.get(f"{admin_root}/settings", headers=owner_headers).status_code
        == 200
    )


def test_file_validation_rejects_invalid_and_excess_files(api_client: Any) -> None:
    """Reject forged, unsupported, empty, and excessive uploads."""

    headers, _ = _account(api_client, "files@example.com")
    business_id = _business(api_client, headers, "Archivos seguros")
    cast(FastAPI, api_client.app).state.assistant_gateway = SafeGateway()
    url = f"/api/v1/businesses/{business_id}/assistant/messages"

    forged = api_client.post(
        url,
        headers=headers,
        data={"message": "Registra esta compra"},
        files={"files": ("fake.png", b"not-a-png", "image/png")},
    )
    unsupported = api_client.post(
        url,
        headers=headers,
        data={"message": "Registra esta compra"},
        files={"files": ("notes.txt", b"private text", "text/plain")},
    )
    empty = api_client.post(
        url,
        headers=headers,
        data={"message": "Registra esta compra"},
        files={"files": ("empty.png", b"", "image/png")},
    )
    too_many = api_client.post(
        url,
        headers=headers,
        data={"message": "Registra esta compra"},
        files=[
            (
                "files",
                (f"image-{index}.png", png_image(), "image/png"),
            )
            for index in range(5)
        ],
    )

    for response in (forged, unsupported, empty, too_many):
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "invalid_business_data"


def test_private_media_cannot_be_reused_by_another_business(api_client: Any) -> None:
    """Keep uploaded images private and hide storage paths and original names."""

    alice_headers, _ = _account(api_client, "media-alice@example.com")
    bob_headers, _ = _account(api_client, "media-bob@example.com")
    alice_business = _business(api_client, alice_headers, "Multimedia Alice")
    bob_business = _business(api_client, bob_headers, "Multimedia Bob")
    uploaded = api_client.post(
        f"/api/v1/businesses/{alice_business}/media",
        headers=alice_headers,
        files={
            "file": (
                "factura-privada.png",
                png_image(),
                "image/png",
            )
        },
    )
    assert uploaded.status_code == 201
    assert "factura-privada" not in uploaded.text
    assert "storage" not in uploaded.text.casefold()

    reused = api_client.post(
        f"/api/v1/businesses/{bob_business}/products",
        headers=bob_headers,
        json={"name": "Producto ajeno", "photo_id": uploaded.json()["id"]},
    )
    assert reused.status_code == 422


def test_secrets_and_validation_values_are_not_exposed(api_client: Any) -> None:
    """Keep API keys, passwords, and environment files out of public outputs."""

    fake_key = "test-only-gemini-secret"
    settings = Settings(
        app_env="production",
        database_url="postgresql+psycopg://user:password@localhost/database",
        gemini_api_key=SecretStr(fake_key),
    )
    assert fake_key not in repr(settings)
    assert fake_key not in str(settings.model_dump())

    invalid = api_client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "password": "private-password-value"},
    )
    assert invalid.status_code == 422
    assert "private-password-value" not in invalid.text
    assert "not-an-email" not in invalid.text
    openapi = api_client.get("/openapi.json")
    assert "GEMINI_API_KEY" not in openapi.text
    assert fake_key not in openapi.text

    root = Path(__file__).parents[2]
    ignored = (root / ".gitignore").read_text(encoding="utf-8")
    example = (root / ".env.example").read_text(encoding="utf-8")
    assert ".env" in ignored
    assert "*.key" in ignored
    assert "GEMINI_API_KEY=" in example
    assert fake_key not in example
