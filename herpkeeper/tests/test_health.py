"""The health endpoint and the panel shell."""

from __future__ import annotations

from app import __version__
from tests.conftest import ClientFactory


def test_health_reports_ok(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_health_answers_on_the_container_loopback(build_client: ClientFactory) -> None:
    with build_client(client=("127.0.0.1", 40000)) as client:
        response = client.get("/health")

    assert response.status_code == 200


def test_index_serves_the_panel(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "HerpKeeper" in response.text
    assert __version__ in response.text


def test_openapi_is_hidden_outside_dev_mode(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/openapi.json")

    assert response.status_code == 404
