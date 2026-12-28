"""Share isolated clients across the API tests."""

import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import AbstractContextManager, asynccontextmanager
from pathlib import Path
from typing import Any, Callable, TypeVar

import httpx
import pytest
from sqlalchemy import create_engine

from pulso.core.config import Settings
from pulso.infrastructure.database.base import Base
from pulso.main import create_app


async def _run_inline(function: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Run a short synchronous test function in the event loop."""

    return function(*args, **kwargs)


@asynccontextmanager
async def _run_context_inline(
    context: AbstractContextManager[Any],
) -> AsyncIterator[Any]:
    """Run a synchronous dependency context without a worker thread."""

    with context as value:
        yield value


StreamItem = TypeVar("StreamItem")


async def _iterate_inline(iterator: Iterator[StreamItem]) -> AsyncIterator[StreamItem]:
    """Avoid unavailable worker portals for deterministic test streams."""

    for item in iterator:
        yield item


@pytest.fixture(autouse=True)
def ignore_private_environment_files(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests independent from private local dotenv files."""

    monkeypatch.setattr(
        Settings, "model_config", {**Settings.model_config, "env_file": None}
    )


@pytest.fixture(autouse=True)
def inline_test_threadpool(monkeypatch: pytest.MonkeyPatch) -> None:
    """Avoid unavailable thread portals in the isolated test runner."""

    monkeypatch.setattr("pulso.api.assistant.iterate_in_threadpool", _iterate_inline)
    # Production still uses Starlette's normal worker thread pool.
    monkeypatch.setattr("fastapi.routing.run_in_threadpool", _run_inline)
    monkeypatch.setattr("fastapi.dependencies.utils.run_in_threadpool", _run_inline)
    monkeypatch.setattr(
        "fastapi.dependencies.utils.contextmanager_in_threadpool", _run_context_inline
    )


class ApiTestClient:
    """Send synchronous test requests through the ASGI application."""

    def __init__(self, app: Any) -> None:
        """Keep the application used by each request."""

        self.app = app

    def request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        """Run one ASGI request without a network server."""

        async def send() -> httpx.Response:
            # The transport executes the complete FastAPI middleware stack.
            transport = httpx.ASGITransport(app=self.app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://test"
            ) as client:
                return await client.request(method, path, **kwargs)

        skip = kwargs.pop("skip_confirmation", False)
        from urllib.parse import urlsplit

        from pulso.api.manual_actions import needs_confirmation

        clean_path = urlsplit(path).path.removeprefix("/api/v1")
        headers = dict(kwargs.get("headers", {}))
        if (
            not skip
            and needs_confirmation(method.upper(), clean_path)
            and headers.get("Authorization")
            and not headers.get("X-Pulso-Confirmation")
        ):
            business_id = clean_path.split("/")[2]
            payload = kwargs.get("json", {})
            if isinstance(payload, dict):
                prepared = self.request(
                    "POST",
                    f"/api/v1/businesses/{business_id}/manual-actions/preview",
                    headers=headers,
                    json={
                        "method": method.upper(),
                        "path": clean_path,
                        "payload": payload,
                    },
                    skip_confirmation=True,
                )
                if prepared.status_code == 200:
                    headers["X-Pulso-Confirmation"] = prepared.json()["confirmation_id"]
                    kwargs["headers"] = headers
        return asyncio.run(send())

    def get(self, path: str, **kwargs: Any) -> httpx.Response:
        """Send a GET request."""

        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> httpx.Response:
        """Send a POST request."""

        return self.request("POST", path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> httpx.Response:
        """Send a PATCH request."""

        return self.request("PATCH", path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> httpx.Response:
        """Send a DELETE request."""

        return self.request("DELETE", path, **kwargs)


@pytest.fixture
def client(tmp_path: Path) -> Iterator[ApiTestClient]:
    """Create the default client with an isolated database."""

    yield from _client_with_database(tmp_path / "client.db")


@pytest.fixture
def api_client(tmp_path: Path) -> Iterator[ApiTestClient]:
    """Create an API client with an isolated SQLite database."""

    yield from _client_with_database(tmp_path / "api_client.db")


def _client_with_database(database_path: Path) -> Iterator[ApiTestClient]:
    """Build one client and release its database engine after use."""

    # Create a complete schema in a temporary database file.
    database_url = f"sqlite:///{database_path}"
    engine = create_engine(database_url)
    Base.metadata.create_all(engine)
    engine.dispose()

    # Let the application own a separate engine for HTTP requests.
    settings = Settings(
        app_env="test",
        database_url=database_url,
    )
    application = create_app(settings)
    yield ApiTestClient(application)

    # Release the application engine after the test ends.
    application.state.engine.dispose()
