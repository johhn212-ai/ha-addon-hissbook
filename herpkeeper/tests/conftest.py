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
from sqlalchemy.orm import Session

from app.db import get_session_factory, reset_engine, session_scope
from app.i18n import DEFAULT_LANGUAGE, LOCALES_DIR, set_language
from app.main import create_app
from app.migrate import upgrade_to_head
from app.seeding import load_seed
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


@pytest.fixture(autouse=True)
def _default_language_after_each_test() -> Iterator[None]:
    """A test that switches the language for itself leaves English to the next.

    The language is a context variable, and every test runs in the same
    context: without this, a test after one that chose Czech would read Czech
    and pass or fail by the order the files were given in.
    """
    yield
    set_language(DEFAULT_LANGUAGE)


@pytest.fixture(autouse=True)
def _no_supervisor_time_zone(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the machine's own TZ out of every test.

    The Supervisor's TZ stands in for an empty time zone option, so a machine
    that happens to set one would otherwise change what the tests count.
    """
    monkeypatch.delenv("TZ", raising=False)


@pytest.fixture
def isolated_database(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Path]:
    """Point the application at an empty database file for one test."""
    path = tmp_path / "herpkeeper.db"
    monkeypatch.setenv("HERPKEEPER_DATABASE_PATH", str(path))
    get_settings.cache_clear()
    reset_engine()
    yield path
    reset_engine()
    get_settings.cache_clear()


@pytest.fixture
def seeded_session(isolated_database: Path) -> Iterator[Session]:
    """Yield a session against a migrated and seeded database.

    The session is rolled back rather than committed on the way out, so a test
    that deliberately provokes a database error still tears down cleanly.
    """
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def build_client(
    monkeypatch: pytest.MonkeyPatch, isolated_database: Path
) -> Iterator[ClientFactory]:
    """Return a factory that builds a test client with a given configuration."""
    created: list[TestClient] = []

    def factory(
        env: Mapping[str, str] | None = None,
        client: tuple[str, int] = INGRESS_CLIENT,
    ) -> TestClient:
        monkeypatch.setenv("HERPKEEPER_DEV_MODE", "0")
        monkeypatch.setenv("HERPKEEPER_SCHEDULED_BACKUP", "0")
        monkeypatch.setenv("HERPKEEPER_LANGUAGE", "auto")
        monkeypatch.setenv("HERPKEEPER_TIMEZONE", "Europe/Prague")
        for key, value in (env or {}).items():
            monkeypatch.setenv(key, value)
        get_settings.cache_clear()
        reset_engine()
        application = create_app()
        _add_test_routes(application)
        test_client = TestClient(application, client=client, raise_server_exceptions=False)
        created.append(test_client)
        return test_client

    yield factory

    for test_client in created:
        test_client.close()
    get_settings.cache_clear()
