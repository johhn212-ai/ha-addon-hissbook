"""Shared test fixtures."""

from __future__ import annotations

import shutil
import stat
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event
from sqlalchemy.orm import Session

from app import db
from app.db import get_session_factory, reset_engine, session_scope
from app.i18n import DEFAULT_LANGUAGE, LOCALES_DIR, set_language
from app.main import create_app
from app.migrate import upgrade_to_head
from app.models import Base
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


async def _echo(request: Request) -> JSONResponse:
    form = await request.form()
    return JSONResponse({"received": dict(form)})


async def _boom() -> JSONResponse:
    message = "intentional failure"
    raise RuntimeError(message)


def _add_test_routes(application: FastAPI) -> None:
    # Module functions, not closures: FastAPI caches every endpoint it has
    # classified for the life of the process, keyed by the function itself.
    application.add_api_route("/echo", _echo, methods=["POST"], name="echo")
    application.add_api_route("/boom", _boom, methods=["GET"], name="boom")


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
def _crowns_unless_a_test_says_otherwise(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keep the tests written against crowns on crowns.

    The add-on's default currency is EUR, but most tests were written when
    the home currency could only be CZK; they set nothing and expect crowns.
    A test about another currency sets HERPKEEPER_CURRENCY itself.
    """
    monkeypatch.setenv("HERPKEEPER_CURRENCY", "CZK")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _no_supervisor_time_zone(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the machine's own TZ out of every test.

    The Supervisor's TZ stands in for an empty time zone option, so a machine
    that happens to set one would otherwise change what the tests count.
    """
    monkeypatch.delenv("TZ", raising=False)


@pytest.fixture(scope="session", autouse=True)
def one_engine(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Engine]:
    """Give every test the same engine, connected to that test's own file.

    The application keeps one engine for the life of its process. The tests
    used to build one per test, and SQLAlchemy keeps part of every engine's
    dialect for the life of the process: each mapper caches its INSERT
    statements by dialect, and each Enum column adapted to a new dialect
    registers the copy with the models' metadata. That cost the test process
    about half a megabyte a test.

    The engine is built once by the application's own function, so the pool,
    the connection arguments and the pragmas are the ones the add-on uses; only
    the file is chosen per connection, from the settings of the running test.
    A caller that names a file of its own still gets an engine of its own.
    """
    build = db.create_database_engine
    shared = build(tmp_path_factory.mktemp("engine") / "unused.db")

    def connect_to_current_file(
        _dialect: Any,  # noqa: ANN401
        _record: Any,  # noqa: ANN401
        cargs: list[Any],
        _cparams: dict[str, Any],
    ) -> None:
        target = get_settings().database_path
        target.parent.mkdir(parents=True, exist_ok=True)
        cargs[0] = str(target.absolute())

    def engine_for(path: Path | None = None) -> Engine:
        return shared if path is None else build(path)

    event.listen(shared, "do_connect", connect_to_current_file)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(db, "create_database_engine", engine_for)
        yield shared
    shared.dispose()


@pytest.fixture(scope="session")
def template_database(one_engine: Engine, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Migrate and seed one database for the whole run, to be copied per test.

    Bringing an empty file to head and loading the catalogue into it takes
    about a second and a half, and most tests only need the result. The
    template is built by the same two calls the application makes at start,
    closed so that nothing of it is left in a write-ahead log, and made read
    only so that no test can change what the next one starts from. Tests of
    the migrations and of the seed itself keep starting from an empty file
    (``isolated_database``).
    """
    path = tmp_path_factory.mktemp("template") / "herpkeeper.db"
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("HERPKEEPER_DATABASE_PATH", str(path))
        get_settings.cache_clear()
        reset_engine()
        try:
            upgrade_to_head()
            with session_scope() as session:
                load_seed(session)
        finally:
            reset_engine()
            get_settings.cache_clear()
    leftovers = sorted(p.name for p in path.parent.iterdir() if p != path)
    if leftovers:
        message = f"the template database left {leftovers} beside it"
        raise RuntimeError(message)
    path.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    return path


# Column types of the models, which live as long as the process does.
_MODEL_TYPES: frozenset[int] = frozenset(
    id(column.type) for table in Base.metadata.tables.values() for column in table.columns
)


def _forget_what_the_test_compiled(engine: Engine) -> None:
    """Drop what the shared engine remembers of one test's statements.

    A test that runs the migrations compiles statements over tables Alembic
    reflects or copies for the occasion. The engine's statement cache keeps
    them, and through them the whole migration script directory, until five
    hundred newer statements push them out; the dialect keeps every column
    type it has processed, under a weak key its own entry holds on to. A new
    engine per test used to drop both, and one engine for the run has to be
    told to. The models' own types stay remembered: an Enum the dialect adapts
    again registers the new copy with the models' metadata for good.
    """
    engine.clear_compiled_cache()
    memos = engine.dialect._type_memos
    for column_type in [key for key in memos if id(key) not in _MODEL_TYPES]:
        del memos[column_type]


@pytest.fixture
def isolated_database(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, one_engine: Engine
) -> Iterator[Path]:
    """Point the application at an empty database file for one test."""
    path = tmp_path / "herpkeeper.db"
    monkeypatch.setenv("HERPKEEPER_DATABASE_PATH", str(path))
    get_settings.cache_clear()
    reset_engine()
    yield path
    reset_engine()
    _forget_what_the_test_compiled(one_engine)
    get_settings.cache_clear()


@pytest.fixture
def seeded_database(isolated_database: Path, template_database: Path) -> Path:
    """Point the application at a migrated and seeded database for one test.

    A copy of the session's template: the same file the application would
    leave after its first start, without paying for that start again.
    """
    shutil.copyfile(template_database, isolated_database)
    return isolated_database


@pytest.fixture
def seeded_session(seeded_database: Path) -> Iterator[Session]:
    """Yield a session against a migrated and seeded database.

    The session is rolled back rather than committed on the way out, so a test
    that deliberately provokes a database error still tears down cleanly.
    """
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@contextmanager
def _clients(monkeypatch: pytest.MonkeyPatch) -> Iterator[ClientFactory]:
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

    try:
        yield factory
    finally:
        for test_client in created:
            test_client.close()
        get_settings.cache_clear()


@pytest.fixture
def build_client(monkeypatch: pytest.MonkeyPatch, seeded_database: Path) -> Iterator[ClientFactory]:
    """Return a factory that builds a test client with a given configuration.

    The database starts as a copy of the template, so the application's own
    start finds it at head and seeded, and only checks that it is.
    """
    with _clients(monkeypatch) as factory:
        yield factory


@pytest.fixture
def build_client_from_empty(
    monkeypatch: pytest.MonkeyPatch, isolated_database: Path
) -> Iterator[ClientFactory]:
    """Return the same factory, but over an empty database file.

    For the tests of the application's first start: it is the start, not the
    template, that has to bring an empty file to head and seed it.
    """
    with _clients(monkeypatch) as factory:
        yield factory
