"""Double submit cookie protection."""

from __future__ import annotations

from app.ingress import CSRF_COOKIE
from tests.conftest import ClientFactory


def test_safe_request_issues_the_cookie(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/")

    assert response.cookies[CSRF_COOKIE]
    assert "SameSite=Strict" in response.headers["set-cookie"]
    assert "HttpOnly" in response.headers["set-cookie"]


def test_post_without_a_token_is_rejected(build_client: ClientFactory) -> None:
    with build_client() as client:
        client.get("/")
        response = client.post("/echo", data={"value": "1"})

    assert response.status_code == 403


def test_post_with_the_header_token_is_accepted(build_client: ClientFactory) -> None:
    with build_client() as client:
        client.get("/")
        token = client.cookies[CSRF_COOKIE]
        response = client.post("/echo", data={"value": "1"}, headers={"X-CSRF-Token": token})

    assert response.status_code == 200
    assert response.json() == {"received": {"value": "1"}}


def test_post_with_the_form_field_is_accepted(build_client: ClientFactory) -> None:
    with build_client() as client:
        client.get("/")
        token = client.cookies[CSRF_COOKIE]
        response = client.post("/echo", data={"value": "1", "csrf_token": token})

    assert response.status_code == 200
    assert response.json() == {"received": {"value": "1", "csrf_token": token}}


def test_post_with_a_wrong_token_is_rejected(build_client: ClientFactory) -> None:
    with build_client() as client:
        client.get("/")
        response = client.post("/echo", data={"value": "1"}, headers={"X-CSRF-Token": "wrong"})

    assert response.status_code == 403


def test_post_without_the_cookie_is_rejected(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.post("/echo", data={"value": "1"}, headers={"X-CSRF-Token": "anything"})

    assert response.status_code == 403
