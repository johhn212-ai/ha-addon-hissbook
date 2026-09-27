"""Access control, ingress prefix and caller identity."""

from __future__ import annotations

from tests.conftest import ClientFactory

INGRESS_PREFIX = "/api/hassio_ingress/abcdef0123456789"


def test_request_from_another_address_is_rejected(build_client: ClientFactory) -> None:
    with build_client(client=("192.0.2.10", 40000)) as client:
        response = client.get("/health")

    assert response.status_code == 403


def test_dev_mode_accepts_any_address(build_client: ClientFactory) -> None:
    with build_client(env={"HERPKEEPER_DEV_MODE": "1"}, client=("192.0.2.10", 40000)) as client:
        response = client.get("/health")

    assert response.status_code == 200


def test_links_carry_the_ingress_prefix(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/", headers={"X-Ingress-Path": INGRESS_PREFIX})

    assert response.status_code == 200
    assert f'href="{INGRESS_PREFIX}/"' in response.text
    assert f'href="{INGRESS_PREFIX}/static/app.css"' in response.text


def test_links_have_no_prefix_without_the_header(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/")

    assert 'href="/static/app.css"' in response.text


def test_display_name_identifies_the_caller(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/", headers={"X-Remote-User-Display-Name": "Test User"})

    assert "Test User" in response.text


def test_user_name_is_the_fallback(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/", headers={"X-Remote-User-Name": "tester"})

    assert "tester" in response.text


def test_a_caller_with_no_name_is_not_labelled(build_client: ClientFactory) -> None:
    """Outside Home Assistant nobody is signed in, so the chip is left off."""
    with build_client(env={"HERPKEEPER_LANGUAGE": "en"}) as client:
        response = client.get("/")

    assert 'class="user"' not in response.text


def test_static_asset_is_served_behind_the_prefix(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/static/app.css", headers={"X-Ingress-Path": INGRESS_PREFIX})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/css")


def test_static_asset_is_served_without_a_prefix(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/static/app.css")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/css")


def test_panel_is_served_behind_the_prefix(build_client: ClientFactory) -> None:
    with build_client() as client:
        response = client.get("/", headers={"X-Ingress-Path": INGRESS_PREFIX})

    assert response.status_code == 200
    assert "HerpKeeper" in response.text
