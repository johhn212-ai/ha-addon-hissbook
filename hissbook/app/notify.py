"""Sending a notification through Home Assistant.

The add-on does not talk to phones. Home Assistant already does, through
whichever notify service the keeper has set up - the companion app, a
Telegram bot, an e-mail - and the add-on hands it a title, a message and a
link back to the panel.

Nothing here may take a screen down or stop a reminder from being shown in the
panel. A notification that cannot be sent is a line in the log and a result
the caller can show, never an exception.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Final

from app.ha_client import SUPERVISOR_TOKEN_ENV, SUPERVISOR_URL, TIMEOUT_SECONDS
from app.i18n import negotiate_language
from app.settings import get_settings

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

# Where the add-on asks the Supervisor about itself; the answer carries the
# address of the panel, which is what a tap on the notification should open.
SELF_INFO_URL: Final[str] = "http://supervisor/addons/self/info"
# What Home Assistant accepts as the name of a service.
SERVICE_NAME: Final[re.Pattern[str]] = re.compile(r"^[a-z0-9_]+$")
PREFIX: Final[str] = "notify."

REASON_OFF: Final[str] = "off"
REASON_BAD_NAME: Final[str] = "bad_name"
REASON_NO_TOKEN: Final[str] = "no_token"  # noqa: S105 - a reason code, not a secret
REASON_FAILED: Final[str] = "failed"


@dataclass(frozen=True)
class Sent:
    """What became of one notification."""

    ok: bool
    reason: str | None = None
    detail: str | None = None


def service_name(raw: str | None = None) -> str | None:
    """Return the notify service to call, or None when there is none to call.

    Keepers copy the name from Home Assistant as `notify.mobile_app_x` as often
    as `mobile_app_x`, and both mean the same service.
    """
    value = (get_settings().notify_service if raw is None else raw).strip().lower()
    if value.startswith(PREFIX):
        value = value[len(PREFIX) :]
    return value or None


def configured() -> bool:
    """Whether notifications are switched on at all."""
    return service_name() is not None


def _token() -> str:
    settings = get_settings()
    return settings.ha_token or os.environ.get(SUPERVISOR_TOKEN_ENV, "")


def _core_url() -> str:
    return (get_settings().ha_url or SUPERVISOR_URL).rstrip("/")


class _PanelAddress:
    """The panel's address, asked for once and kept.

    The Supervisor knows it; a development setup pointed at another Home
    Assistant has no Supervisor to ask, and gets notifications without a link.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._asked = False
        self._url: str | None = None

    def get(self) -> str | None:
        with self._lock:
            if self._asked:
                return self._url
            self._asked = True
        found = self._ask()
        with self._lock:
            self._url = found
        return found

    def reset(self) -> None:
        with self._lock:
            self._asked = False
            self._url = None

    @staticmethod
    def _ask() -> str | None:
        if get_settings().ha_url:
            return None
        token = os.environ.get(SUPERVISOR_TOKEN_ENV, "")
        if not token:
            return None
        request = urllib.request.Request(
            SELF_INFO_URL,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
            _LOGGER.warning("The Supervisor did not say where the panel is: %s", error)
            return None
        data = payload.get("data") if isinstance(payload, dict) else None
        if isinstance(data, dict) and isinstance(data.get("slug"), str):
            panel_slug.value = data["slug"]
        url = data.get("ingress_url") if isinstance(data, dict) else None
        return url if isinstance(url, str) and url else None


class _Slug:
    """The add-on's slug as the Supervisor names it, learnt with the panel address."""

    value: str | None = None


panel_slug: Final[_Slug] = _Slug()
panel_address: Final[_PanelAddress] = _PanelAddress()


def deep_link(path: str) -> str | None:
    """Return an address that opens one page of the add-on inside Home Assistant.

    `/hassio/ingress/<slug>/<path>` opens the panel on that page in the browser
    and in the companion app, which keeps its own login. Without the slug - a
    development setup with no Supervisor - there is no address to give.
    """
    panel_address.get()
    if not panel_slug.value:
        return None
    return f"/hassio/ingress/{panel_slug.value}/{path.lstrip('/')}"


def _body(title: str, message: str, link: str | None) -> dict[str, Any]:
    body: dict[str, Any] = {"title": title, "message": message}
    if link:
        # url opens the page on iOS, clickAction on Android; both are ignored
        # by services that know neither.
        body["data"] = {"url": link, "clickAction": link}
    return body


def send(title: str, message: str, *, link: str | None = None, service: str | None = None) -> Sent:
    """Send one notification through the configured notify service, or the one named."""
    service = service_name(service) if service else service_name()
    if service is None:
        return Sent(ok=False, reason=REASON_OFF)
    if not SERVICE_NAME.match(service):
        return Sent(ok=False, reason=REASON_BAD_NAME, detail=service)
    token = _token()
    if not token:
        return Sent(ok=False, reason=REASON_NO_TOKEN)

    target = link if link is not None else panel_address.get()
    request = urllib.request.Request(  # noqa: S310 - the address is ours, not a user's
        f"{_core_url()}/api/services/notify/{service}",
        data=json.dumps(_body(title, message, target)).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
            response.read()
    except urllib.error.HTTPError as error:
        _LOGGER.warning("notify.%s answered %s", service, error.code)
        return Sent(ok=False, reason=REASON_FAILED, detail=str(error.code))
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        _LOGGER.warning("notify.%s could not be reached: %s", service, error)
        return Sent(ok=False, reason=REASON_FAILED, detail=str(error))
    _LOGGER.info("Sent a notification through notify.%s", service)
    return Sent(ok=True)


class _CoreLanguage:
    """The language Home Assistant itself is set to, asked for once and kept.

    With the add-on's own language on "auto" there is no browser to ask when a
    notification is written in the night, so it follows Home Assistant.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._asked = False
        self._language: str | None = None

    def get(self) -> str | None:
        with self._lock:
            if self._asked:
                return self._language
            self._asked = True
        found = self._ask()
        with self._lock:
            self._language = found
        return found

    def reset(self) -> None:
        with self._lock:
            self._asked = False
            self._language = None

    @staticmethod
    def _ask() -> str | None:
        token = _token()
        if not token:
            return None
        request = urllib.request.Request(  # noqa: S310 - the address is ours, not a user's
            f"{_core_url()}/api/config",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
            _LOGGER.warning("Home Assistant did not say its language: %s", error)
            return None
        value = payload.get("language") if isinstance(payload, dict) else None
        return value if isinstance(value, str) and value else None


core_language: Final[_CoreLanguage] = _CoreLanguage()


def language() -> str:
    """Return the language notifications are written in."""
    chosen = get_settings().language
    if chosen != "auto":
        return chosen
    return negotiate_language(core_language.get())
