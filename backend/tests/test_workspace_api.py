"""Check persisted private media, real provider counters, and profile names."""

from collections.abc import Iterable
from pathlib import Path

from conftest import ApiTestClient
from media_samples import png_image
from test_product_pricing import account

from pulso.application.assistant_models import (
    AssistantModelRequest,
    AssistantModelResult,
    AssistantPlan,
    AssistantSettingsData,
    AssistantStreamPart,
)
from pulso.application.assistant_tools import ToolDefinition
from pulso.domain.exceptions import ModelRateLimitExceeded


class UsageGateway:
    """Return known provider counts without a network request."""

    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail

    def generate_plan(
        self,
        request: AssistantModelRequest,
        *,
        settings: AssistantSettingsData,
        tools: tuple[ToolDefinition, ...],
    ) -> AssistantModelResult:
        if self.fail:
            raise ModelRateLimitExceeded("Se alcanzó el límite de solicitudes")
        return AssistantModelResult(
            plan=AssistantPlan(
                status="answer",
                message="Archivo recibido para revisar los datos de tu negocio.",
            ),
            input_tokens=10,
            output_tokens=5,
            total_tokens=18,
        )

    def stream_parts(
        self, request: AssistantModelRequest, *, settings: AssistantSettingsData
    ) -> Iterable[AssistantStreamPart]:
        yield AssistantStreamPart(
            text="Puedo ayudarte con los registros y las operaciones de tu negocio. "
            * 3
        )
        yield AssistantStreamPart(
            text="Revisamos los datos antes de guardarlos.",
            input_tokens=8,
            output_tokens=6,
            total_tokens=17,
        )

    def stream_text(
        self, request: AssistantModelRequest, *, settings: AssistantSettingsData
    ) -> Iterable[str]:
        for part in self.stream_parts(request, settings=settings):
            yield part.text


def test_registration_name_is_persisted_on_login_and_me(
    api_client: ApiTestClient,
) -> None:
    payload = {
        "email": "named@example.com",
        "password": "strong-password-123",
        "display_name": "María",
    }
    registered = api_client.post("/api/v1/auth/register", json=payload)
    assert registered.status_code == 201
    assert registered.json()["display_name"] == "María"
    login = api_client.post(
        "/api/v1/auth/login",
        json={"email": payload["email"], "password": payload["password"]},
    )
    assert login.json()["user"]["display_name"] == "María"
    me = api_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    assert me.json()["display_name"] == "María"
    assert "password" not in me.text


def test_chat_files_survive_history_and_delete_without_deleting_records(
    api_client: ApiTestClient, tmp_path: Path
) -> None:
    headers, root = account(api_client)
    api_client.app.state.settings = api_client.app.state.settings.model_copy(
        update={"media_storage_path": tmp_path}
    )
    api_client.app.state.assistant_gateway = UsageGateway()
    reply = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={"message": "Lee esta lista de compras"},
        files={"files": ("lista.png", png_image(), "image/png")},
    )
    assert reply.status_code == 200, reply.text
    files = api_client.get(f"{root}/files", headers=headers).json()
    assert len(files) == 1
    file = files[0]
    assert file["name"] == "lista.png"
    assert file["size_bytes"] == len(png_image())
    assert file["thread_id"] == reply.json()["thread_id"]
    assert "storage_key" not in file
    history = api_client.get(f"{root}/assistant/history", headers=headers).json()
    assert history[0]["messages"][0]["details"]["attachments"][0]["id"] == file["id"]
    content = api_client.get(f"{root}/files/{file['id']}/content", headers=headers)
    assert content.content == png_image()
    product = api_client.post(
        f"{root}/products",
        headers=headers,
        json={"name": "Producto con foto", "photo_id": file["id"], "sale_price": "16"},
    ).json()
    removed = api_client.delete(f"{root}/files/{file['id']}", headers=headers)
    assert removed.status_code == 204
    assert (
        api_client.get(
            f"{root}/files/{file['id']}/content", headers=headers
        ).status_code
        == 404
    )
    assert (
        api_client.get(f"{root}/media/{file['id']}", headers=headers).status_code == 404
    )
    assert api_client.get(f"{root}/files", headers=headers).json() == []
    saved = api_client.get(f"{root}/products/{product['id']}", headers=headers).json()
    assert saved["name"] == "Producto con foto"
    assert saved["sale_price"] == "16.00"
    assert saved["photo_id"] is None
    assert (
        len(
            api_client.get(f"{root}/assistant/history", headers=headers).json()[0][
                "messages"
            ]
        )
        == 2
    )


def test_files_and_usage_are_isolated_and_chat_media_stays_private(
    api_client: ApiTestClient, tmp_path: Path
) -> None:
    owner, root = account(api_client)
    api_client.app.state.settings = api_client.app.state.settings.model_copy(
        update={"media_storage_path": tmp_path}
    )
    api_client.app.state.assistant_gateway = UsageGateway()
    api_client.post(
        f"{root}/assistant/messages",
        headers=owner,
        files={"files": ("private.png", png_image(), "image/png")},
    )
    file_id = api_client.get(f"{root}/files", headers=owner).json()[0]["id"]
    member, _ = account(api_client, "workspace-member@example.com")
    outsider, other_root = account(api_client, "workspace-outsider@example.com")
    added = api_client.post(
        f"{root}/members",
        headers=owner,
        json={"email": "workspace-member@example.com", "role": "member"},
    )
    assert added.status_code == 201
    assert api_client.get(f"{root}/files", headers=member).json() == []
    assert (
        api_client.get(f"{root}/files/{file_id}/content", headers=member).status_code
        == 404
    )
    assert api_client.get(f"{root}/media/{file_id}", headers=member).status_code == 404
    assert (
        api_client.delete(f"{root}/files/{file_id}", headers=member).status_code == 403
    )
    assert (
        api_client.get(
            f"{other_root}/files/{file_id}/content", headers=outsider
        ).status_code
        == 404
    )
    assert api_client.get(f"{root}/ai-usage", headers=outsider).status_code == 403
    photo_product = api_client.post(
        f"{root}/products",
        headers=owner,
        json={"name": "Foto compartida", "photo_id": file_id},
    )
    assert photo_product.status_code == 201
    shared = api_client.get(f"{root}/files", headers=member).json()
    assert shared[0]["thread_id"] is None
    assert shared[0]["conversation_title"] is None
    assert (
        api_client.get(f"{root}/files/{file_id}/content", headers=member).status_code
        == 200
    )
    assert api_client.get(f"{root}/media/{file_id}", headers=member).status_code == 200


def test_usage_tracks_complete_streamed_and_failed_calls_without_guessing_cost(
    api_client: ApiTestClient,
) -> None:
    headers, root = account(api_client)
    api_client.app.state.assistant_gateway = UsageGateway()
    empty = api_client.get(f"{root}/ai-usage", headers=headers).json()
    assert empty["requests"] == 0 and empty["total_tokens"] is None
    complete = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={"message": "Hola, ayúdame con mi negocio"},
    )
    assert complete.status_code == 200
    streamed = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={"message": "Hola, ayúdame con mi negocio", "response_mode": "stream"},
    )
    assert "event: chunk" in streamed.text
    assert "event: done" in streamed.text
    api_client.app.state.assistant_gateway = UsageGateway(fail=True)
    failed = api_client.post(
        f"{root}/assistant/messages",
        headers=headers,
        data={"message": "Hola, ayúdame con mi negocio"},
    )
    assert failed.status_code == 429
    result = api_client.get(f"{root}/ai-usage", headers=headers).json()
    assert result["requests"] == 3
    assert result["successful_requests"] == 2
    assert result["failed_requests"] == 1
    assert sum(row["requests"] for row in result["requests_by_model"]) == 3
    assert sum(row["requests"] for row in result["requests_by_date"]) == 3
    assert result["quota_remaining"] is None and result["provider_rpm"] is None
    assert result["measured_requests"] == 2
    assert result["input_tokens"] == 18
    assert result["output_tokens"] == 11
    assert result["total_tokens"] == 35
    assert result["estimated_cost"] is None
    assert any(item["status"] == "quota" for item in result["entries"])
    assert "prompt" not in result and "api_key" not in result
