"""Shared test fixtures."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from pathlib import Path

import pytest
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from app.i18n import LOCALES_DIR
from app.main import create_app
from app.settings import get_settings

INGRESS_CLIENT = ("172.30.32.2", 51234)

ClientFactory = Callable[..., TestClient]


@pytest.fixture(scope="session", autouse=True)
def compiled_catalogues() -> None:
    """Compile the .po catalogues so the application can load them."""
    for source in sorted(LOCALES_DIR.glob("*/LC_MESSAGES/messages.po")):
        target = Path(str(source)[: -len(".po")] + ".mo")
        with source.open("rb") as handle:
            catalogue = read_po(handle)
        with target.open("wb") as handle:
            write_mo(handle, catalogue)


def _add_test_routes(application: FastAPI) -> None:
    @application.post("/echo", name="echo")
    async def echo(request: Request) -> JSONResponse:
        form = await request.form()
        return JSONResponse({"received": dict(form)})

    @application.get("/boom", name="boom")
    async def boom() -> JSONResponse:
        message = "intentional failure"
        raise RuntimeError(message)


@pytest.fixture
def build_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[ClientFactory]:
    """Return a factory that builds a test client with a given configuration."""
    created: list[TestClient] = []

    def factory(
        env: Mapping[str, str] | None = None,
        client: tuple[str, int] = INGRESS_CLIENT,
    ) -> TestClient:
        monkeypatch.setenv("HERPKEEPER_DEV_MODE", "0")
        monkeypatch.setenv("HERPKEEPER_LANGUAGE", "auto")
        monkeypatch.setenv("HERPKEEPER_TIMEZONE", "Europe/Prague")
        for key, value in (env or {}).items():
            monkeypatch.setenv(key, value)
        get_settings.cache_clear()
        application = create_app()
        _add_test_routes(application)
        test_client = TestClient(application, client=client, raise_server_exceptions=False)
        created.append(test_client)
        return test_client

    yield factory

    for test_client in created:
        test_client.close()
    get_settings.cache_clear()
