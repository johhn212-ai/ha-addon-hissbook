"""Asking Home Assistant, and behaving when it does not answer.

Every test here is about the unhappy path, because the happy one is a JSON
document. What matters is that a Home Assistant which is restarting costs the
panel one timeout rather than one per screen, and that a missing reading is a
dash rather than an exception.
"""

from __future__ import annotations

import json
import urllib.error
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.ha_client import CACHE_FOR, PAUSE_AFTER_FAILURE, EntityState, HomeAssistant

ROWS: list[dict[str, Any]] = [
    {
        "entity_id": "sensor.warm",
        "state": "31.4",
        "attributes": {"unit_of_measurement": "°C", "friendly_name": "Teplý konec"},
        "last_changed": "2026-09-27T20:00:00+00:00",
    },
    {
        "entity_id": "sensor.humidity",
        "state": "58",
        "attributes": {"unit_of_measurement": "%"},
    },
    {"entity_id": "sensor.broken", "state": "unavailable", "attributes": {}},
    {"state": "42"},
]


class Answering:
    """A Home Assistant that answers, and counts how often it was asked."""

    def __init__(self, rows: list[dict[str, Any]] | None = None) -> None:
        self.rows = rows if rows is not None else ROWS
        self.calls = 0

    def __call__(self) -> list[dict[str, Any]]:
        self.calls += 1
        return json.loads(json.dumps(self.rows))


class Silent:
    """A Home Assistant that is not there."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> list[dict[str, Any]]:
        self.calls += 1
        raise urllib.error.URLError("connection refused")


def _client(fetch: Any, token: str = "synthetic") -> HomeAssistant:  # noqa: ANN401, S107
    client = HomeAssistant(url="http://ha.invalid", token=token)
    client._fetch = fetch  # type: ignore[method-assign]
    return client


def test_a_reading_comes_back_with_its_unit() -> None:
    client = _client(Answering())
    client.refresh()

    warm = client.state("sensor.warm")

    assert warm is not None
    assert warm.shown() == "31.4 °C"
    assert warm.number == pytest.approx(31.4)
    assert warm.tenths == 314
    assert warm.name == "Teplý konec"
    assert warm.changed_at == datetime(2026, 9, 27, 20, tzinfo=UTC)


def test_an_entity_with_no_reading_is_a_dash_and_not_an_error() -> None:
    client = _client(Answering())
    client.refresh()

    broken = client.state("sensor.broken")

    assert broken is not None
    assert not broken.known
    assert broken.shown() == "—"
    assert broken.number is None


def test_an_entity_that_does_not_exist_is_simply_absent() -> None:
    client = _client(Answering())
    client.refresh()

    assert client.state("sensor.never_configured") is None
    assert client.states(["sensor.warm", "sensor.nope"]).keys() == {"sensor.warm"}


def test_a_row_without_an_entity_id_is_skipped() -> None:
    client = _client(Answering())

    client.refresh()

    assert client.states(["sensor.warm", "sensor.humidity"]).keys() == {
        "sensor.warm",
        "sensor.humidity",
    }


def test_a_screen_never_waits_for_home_assistant() -> None:
    """Rendering reads memory. The asking is somebody else's job."""
    fetch = Answering()
    client = _client(fetch)

    assert client.state("sensor.warm") is None
    assert client.states(["sensor.warm"]) == {}
    assert fetch.calls == 0


def test_the_answer_is_kept_for_a_minute() -> None:
    fetch = Answering()
    client = _client(fetch)
    now = datetime(2026, 9, 27, 12, tzinfo=UTC)

    client.refresh(now)
    client.refresh(now + CACHE_FOR - timedelta(seconds=1))

    assert fetch.calls == 1

    client.refresh(now + CACHE_FOR + timedelta(seconds=1))

    assert fetch.calls == 2


def test_a_home_assistant_that_is_down_is_asked_once_a_minute_at_most() -> None:
    """A screen full of boxes must not become a screen full of timeouts."""
    fetch = Silent()
    client = _client(fetch)
    now = datetime(2026, 9, 27, 12, tzinfo=UTC)

    for _ in range(20):
        client.refresh(now)

    assert fetch.calls == 1
    assert not client.answered

    client.refresh(now + PAUSE_AFTER_FAILURE + timedelta(seconds=1))

    assert fetch.calls == 2


def test_a_failure_is_reported_once_rather_than_on_every_screen(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = _client(Silent())
    now = datetime(2026, 9, 27, 12, tzinfo=UTC)

    with caplog.at_level("WARNING", logger="app.ha_client"):
        client.refresh(now)
        client.refresh(now + PAUSE_AFTER_FAILURE + timedelta(seconds=1))
        client.refresh(now + 2 * PAUSE_AFTER_FAILURE + timedelta(seconds=2))

    assert caplog.text.count("did not answer") == 1


def test_readings_survive_a_home_assistant_that_goes_away() -> None:
    """What was read a minute ago is better than nothing on the screen."""
    fetch = Answering()
    client = _client(fetch)
    now = datetime(2026, 9, 27, 12, tzinfo=UTC)
    client.refresh(now)

    client._fetch = Silent()  # type: ignore[method-assign]
    client.refresh(now + CACHE_FOR + timedelta(seconds=1))

    assert client.state("sensor.warm") is not None


def test_nothing_is_asked_when_there_is_no_token() -> None:
    fetch = Answering()
    client = _client(fetch, token="")

    assert not client.configured
    assert not client.refresh()
    assert client.state("sensor.warm") is None
    assert fetch.calls == 0


def test_a_comma_in_a_reading_is_still_a_number() -> None:
    state = EntityState("sensor.x", "31,4", "°C")

    assert state.number == pytest.approx(31.4)
    assert state.tenths == 314


def test_the_background_watch_fills_the_cache_and_keeps_going() -> None:
    """The loop is what makes a screen able to read memory and never wait."""
    import asyncio
    import contextlib

    from app import scheduler

    fetch = Answering()
    client = _client(fetch)

    async def run() -> None:
        task = asyncio.create_task(scheduler.watch_home_assistant(client))
        await asyncio.sleep(0.05)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    asyncio.run(run())

    assert fetch.calls == 1
    assert client.state("sensor.warm") is not None


def test_the_background_watch_does_not_start_without_a_token() -> None:
    import asyncio

    from app import scheduler

    fetch = Answering()
    client = _client(fetch, token="")

    asyncio.run(scheduler.watch_home_assistant(client))

    assert fetch.calls == 0
