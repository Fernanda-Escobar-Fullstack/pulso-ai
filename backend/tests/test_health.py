"""Check the HTTP responses of the API."""

from fastapi.testclient import TestClient


def test_health_returns_ok(client: TestClient) -> None:
    """Return a successful health response."""
    # Request the endpoint used by health checks.
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_openapi_lists_health_endpoint(client: TestClient) -> None:
    """Show the health route in the OpenAPI document."""
    # Swagger reads this document to display the available routes.
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert "/api/v1/health" in response.json()["paths"]


def test_docs_page_is_available(client: TestClient) -> None:
    """Return the Swagger documentation page."""
    # FastAPI generates the documentation page automatically.
    response = client.get("/docs")
    assert response.status_code == 200


def test_unknown_endpoint_returns_404(client: TestClient) -> None:
    """Return not found when a route does not exist."""
    # Requests to unknown routes must return a 404 status.
    response = client.get("/api/v1/unknown")
    assert response.status_code == 404


def test_readiness_checks_the_database(api_client: TestClient) -> None:
    """Confirm that the readiness endpoint can reach the database."""

    response = api_client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
