"""Hearing a tag scanned anywhere in the house, and answering on the phone that read it.

Home Assistant fires ``tag_scanned`` when its companion app reads a tag, by
NFC on Android or iPhone, or by the camera from a QR code. The event carries
the tag id and the device that read it. This keeps one websocket open to Home
Assistant through the Supervisor, subscribed to that event alone, and for a
tag of this collection (``app.tags``):

* remembers it as the latest scan, so the add-on's overview offers it at the
  top for a few minutes - the answer even when no notification gets through;
* sends a notification to the phone that scanned, whose tap opens the quick
  actions for that animal or place, falling back to the configured notify
  service when the phone cannot be told apart.

A connection that drops is opened again after a pause, longer each time up to
a few minutes, so a Home Assistant restart costs nothing but a few scans.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import threading
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from app import notify, tags
from app.db import session_scope
from app.ha_client import SUPERVISOR_TOKEN_ENV
from app.i18n import gettext, set_language
from app.settings import get_settings

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

SUPERVISOR_WS: Final[str] = "ws://supervisor/core/websocket"
EVENT: Final[str] = "tag_scanned"
FIRST_PAUSE: Final[float] = 5.0
LONGEST_PAUSE: Final[float] = 300.0
# How long the overview offers the latest scan.
FRESH_FOR: Final[timedelta] = timedelta(minutes=5)


@dataclass(frozen=True)
class Scan:
    """One tag of this collection read by a phone."""

    tag_id: str
    at: datetime
    device: str | None = None


class _Latest:
    """The latest scan, shared between the listener and the screens."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._scan: Scan | None = None

    def put(self, scan: Scan) -> None:
        with self._lock:
            self._scan = scan

    def get(self, now: datetime | None = None) -> Scan | None:
        moment = now or datetime.now(UTC)
        with self._lock:
            scan = self._scan
        if scan is None or moment - scan.at > FRESH_FOR:
            return None
        return scan

    def clear(self) -> None:
        with self._lock:
            self._scan = None


latest: Final[_Latest] = _Latest()


def _url_and_token() -> tuple[str, str] | None:
    settings = get_settings()
    if settings.ha_url:
        base = settings.ha_url.rstrip("/")
        return re.sub(r"^http", "ws", base) + "/api/websocket", settings.ha_token
    token = os.environ.get(SUPERVISOR_TOKEN_ENV, "")
    return (SUPERVISOR_WS, token) if token else None


def notify_service_for(device_name: str | None) -> str | None:
    """Return the companion app's notify service for a device name, as HA builds it.

    Home Assistant names it ``mobile_app_`` and the device name made into a
    slug: lower case, accents dropped, anything else an underscore.
    """
    if not device_name:
        return None
    plain = unicodedata.normalize("NFKD", device_name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "_", plain.lower()).strip("_")
    return f"mobile_app_{slug}" if slug else None


def handle(tag_id: str, device_name: str | None, now: datetime | None = None) -> bool:
    """Act on one scanned tag: remember it and tell the phone. Return whether it was ours."""
    with session_scope() as session:
        found = tags.resolve(session, tag_id)
        if found is None:
            return False
        name = found.name
        path = f"tag/{tags.parse(tag_id)}"
    latest.put(
        Scan(tag_id=tags.parse(tag_id) or tag_id, at=now or datetime.now(UTC), device=device_name)
    )
    set_language(notify.language())
    link = notify.deep_link(path)
    message = gettext("Tap for quick actions.")
    target = notify_service_for(device_name)
    sent = notify.send(name, message, link=link, service=target) if target else None
    # The phone's own service is not there under that name: the household's
    # usual one still gets it.
    if (sent is None or not sent.ok) and notify.configured():
        notify.send(name, message, link=link)
    return True


async def _device_names(socket: Any, next_id: int) -> tuple[dict[str, str], int]:  # noqa: ANN401
    await socket.send(json.dumps({"id": next_id, "type": "config/device_registry/list"}))
    while True:
        reply = json.loads(await socket.recv())
        if reply.get("id") == next_id:
            break
    names: dict[str, str] = {}
    for device in reply.get("result") or []:
        if isinstance(device, dict) and device.get("id"):
            names[str(device["id"])] = str(device.get("name_by_user") or device.get("name") or "")
    return names, next_id + 1


async def _listen_once(url: str, token: str) -> None:
    from websockets.asyncio.client import connect

    async with connect(url, max_size=8 * 1024 * 1024) as socket:
        hello = json.loads(await socket.recv())
        if hello.get("type") != "auth_required":
            raise ConnectionError(str(hello.get("type")))
        await socket.send(json.dumps({"type": "auth", "access_token": token}))
        answer = json.loads(await socket.recv())
        if answer.get("type") != "auth_ok":
            raise PermissionError(str(answer.get("type")))
        names, next_id = await _device_names(socket, 1)
        await socket.send(
            json.dumps({"id": next_id, "type": "subscribe_events", "event_type": EVENT})
        )
        _LOGGER.info("Listening for tags scanned in Home Assistant")
        async for raw in socket:
            message = json.loads(raw)
            if message.get("type") != "event":
                continue
            data = (message.get("event") or {}).get("data") or {}
            tag_id = str(data.get("tag_id") or "")
            if tags.parse(tag_id) is None:
                continue
            device_id = str(data.get("device_id") or "")
            if device_id and device_id not in names:
                names, next_id = await _device_names(socket, next_id + 1)
            await asyncio.to_thread(handle, tag_id, names.get(device_id))


async def run() -> None:
    """Listen for scanned tags for as long as the add-on runs."""
    pause = FIRST_PAUSE
    while True:
        where = _url_and_token()
        if where is None:
            _LOGGER.info("No Home Assistant to listen to for tags")
            return
        try:
            await _listen_once(*where)
            pause = FIRST_PAUSE
        except asyncio.CancelledError:
            raise
        except PermissionError:
            _LOGGER.warning("Home Assistant refused the token; tags will not be heard")
            return
        except Exception as error:
            _LOGGER.warning("Lost Home Assistant's events (%s); trying again", error)
        await asyncio.sleep(pause)
        pause = min(pause * 2, LONGEST_PAUSE)


__all__ = ["FRESH_FOR", "Scan", "handle", "latest", "notify_service_for", "run"]
