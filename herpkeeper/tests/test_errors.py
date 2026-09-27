"""Error responses stay translated and never leak a traceback."""

from __future__ import annotations

from tests.conftest import ClientFactory


def test_unknown_page_returns_a_translated_page(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/does-not-exist", headers={"Accept-Language": "cs"})

    assert response.status_code == 404
    assert "Tato stránka neexistuje." in response.text
    assert "Traceback" not in response.text


def test_unknown_page_is_english_by_default(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/does-not-exist")

    assert response.status_code == 404
    assert "This page does not exist." in response.text


def test_htmx_request_gets_a_fragment(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/does-not-exist", headers={"HX-Request": "true"})

    assert response.status_code == 404
    assert "<!DOCTYPE html>" not in response.text
    assert "inline-error" in response.text


def test_json_client_gets_json(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/does-not-exist", headers={"Accept": "application/json"})

    assert response.status_code == 404
    assert response.json() == {"status": 404, "detail": "This page does not exist."}


def test_unexpected_error_returns_a_page_without_a_traceback(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/boom")

    assert response.status_code == 500
    assert "Something went wrong on our side." in response.text
    assert "intentional failure" not in response.text
    assert "Traceback" not in response.text
