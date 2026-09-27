"""Asking Home Assistant what the boxes actually read.

This is the one thing the panel cannot do on its own, and the reason it is an
add-on rather than a web page: Home Assistant already measures every enclosure,
and repeating that work would mean two sets of sensors disagreeing with each
other.

Four rules hold the whole module together, and all four exist because the panel
has to open on a phone in a cold room while Home Assistant is restarting:

* no screen ever waits for Home Assistant — the asking is done by a task in the
  background and a request only ever reads what is already in memory;
* nothing waits long — the background fetch gives up after five seconds;
* nothing asks twice — an answer is kept for a minute;
* nothing keeps knocking — after a failure the next minute is spent not asking.

The first of those is the one that matters. A client that fetches while a page
is being rendered makes every screen as slow as the worst timeout, and the
screens are opened one-handed while holding a snake.

A reading that cannot be had is not an error. It is a dash on the screen and a
line in the log, once.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from app.settings import get_settings

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

# Inside an add-on with homeassistant_api, this is where the core API lives and
# the Supervisor hands over the token in the environment.
SUPERVISOR_URL: Final[str] = "http://supervisor/core"
# The name of the variable, not a token: the Supervisor puts the real one there.
SUPERVISOR_TOKEN_ENV: Final[str] = "SUPERVISOR_TOKEN"  # noqa: S105

TIMEOUT_SECONDS: Final[float] = 5.0
CACHE_FOR: Final[timedelta] = timedelta(seconds=60)
PAUSE_AFTER_FAILURE: Final[timedelta] = timedelta(seconds=60)

# States Home Assistant uses for "there is no reading", which must never be
# shown as though they were one.
ABSENT: Final[frozenset[str]] = frozenset({"unknown", "unavailable", "none", ""})


@dataclass(frozen=True)
class EntityState:
    """What one entity reads, as far as the panel cares."""

    entity_id: str
    state: str
    unit: str | None = None
    name: str | None = None
    changed_at: datetime | None = None

    @property
    def known(self) -> bool:
        """Whether there is a reading at all."""
        return self.state.lower() not in ABSENT

    @property
    def number(self) -> float | None:
        """The reading as a number, when it is one."""
        try:
            return float(self.state.replace(",", "."))
        except (TypeError, ValueError):
            return None

    @property
    def tenths(self) -> int | None:
        """The reading in whole tenths, to compare with a stored target."""
        value = self.number
        return None if value is None else round(value * 10)

    def shown(self) -> str:
        """What to print: the reading with its unit, or a dash."""
        if not self.known:
            return "—"
        return f"{self.state} {self.unit}".strip() if self.unit else self.state


def _parse_changed(raw: Any) -> datetime | None:  # noqa: ANN401
    if not isinstance(raw, str):
        return None
    try:
        return datetime.fromisoformat(raw).astimezone(UTC)
    except ValueError:
        return None


class HomeAssistant:
    """A read only view of Home Assistant's states, cached and forgiving."""

    def __init__(self, url: str | None = None, token: str | None = None) -> None:
        settings = get_settings()
        self._url = (url or settings.ha_url or SUPERVISOR_URL).rstrip("/")
        self._token = token or settings.ha_token or os.environ.get(SUPERVISOR_TOKEN_ENV, "")
        self._lock = threading.Lock()
        self._states: dict[str, EntityState] = {}
        self._fetched_at: datetime | None = None
        self._paused_until: datetime | None = None
        self._reported = False

    @property
    def configured(self) -> bool:
        """Whether there is anything to ask at all."""
        return bool(self._token)

    def reset(self) -> None:
        """Forget what was cached; used by tests and after a settings change."""
        with self._lock:
            self._states = {}
            self._fetched_at = None
            self._paused_until = None
            self._reported = False

    def _fresh(self, now: datetime) -> bool:
        return self._fetched_at is not None and now - self._fetched_at < CACHE_FOR

    def _fetch(self) -> list[dict[str, Any]]:
        request = urllib.request.Request(  # noqa: S310 - the scheme is ours, not a user's
            f"{self._url}/api/states",
            headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
            payload = json.loads(response.read().decode("utf-8"))
        return payload if isinstance(payload, list) else []

    def refresh(self, now: datetime | None = None) -> bool:
        """Fetch the states unless they are fresh or we are in a pause."""
        moment = now or datetime.now(UTC)
        with self._lock:
            if not self.configured:
                return False
            if self._fresh(moment):
                return True
            if self._paused_until and moment < self._paused_until:
                return bool(self._states)

        try:
            rows = self._fetch()
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
            with self._lock:
                self._paused_until = moment + PAUSE_AFTER_FAILURE
                if not self._reported:
                    self._reported = True
                    _LOGGER.warning("Home Assistant did not answer: %s", error)
            return False

        states: dict[str, EntityState] = {}
        for row in rows:
            entity_id = row.get("entity_id")
            if not isinstance(entity_id, str):
                continue
            attributes = row.get("attributes") or {}
            states[entity_id] = EntityState(
                entity_id=entity_id,
                state=str(row.get("state", "")),
                unit=attributes.get("unit_of_measurement"),
                name=attributes.get("friendly_name"),
                changed_at=_parse_changed(row.get("last_changed")),
            )
        with self._lock:
            self._states = states
            self._fetched_at = moment
            self._paused_until = None
            self._reported = False
        _LOGGER.debug("Read %s states from Home Assistant", len(states))
        return True

    def state(self, entity_id: str) -> EntityState | None:
        """Return one entity's reading from memory, without asking anybody.

        Rendering a page never reaches out over the network: whatever the
        background refresh last brought back is what the screen shows.
        """
        if not entity_id:
            return None
        with self._lock:
            return self._states.get(entity_id)

    def states(self, entity_ids: list[str]) -> dict[str, EntityState]:
        """Return the readings held for these entities, from memory."""
        if not entity_ids:
            return {}
        with self._lock:
            return {key: self._states[key] for key in entity_ids if key in self._states}

    @property
    def answered(self) -> bool:
        """Whether Home Assistant has answered at least once."""
        with self._lock:
            return self._fetched_at is not None


_client: HomeAssistant | None = None
_client_lock: Final[threading.Lock] = threading.Lock()


def get_client() -> HomeAssistant:
    """Return the process wide client, built on first use."""
    global _client
    with _client_lock:
        if _client is None:
            _client = HomeAssistant()
        return _client


def reset_client() -> None:
    """Drop the cached client; used by tests and when settings change."""
    global _client
    with _client_lock:
        _client = None
