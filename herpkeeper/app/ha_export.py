"""Telling Home Assistant what the collection needs, as entities it can automate on.

The panel is for looking; an automation needs a number. How many animals are
due to be fed today, how many hoppers are in the room, whether anything is
running low, how old the oldest crickets are, how long until the next clutch
may hatch, when the last backup ran - each is an entity under one device,
"HerpKeeper".

Three decisions shape the module.

*MQTT discovery first, the REST API as a fallback.* Discovery gives the
entities a device, a unique id and an availability topic with a last will, so
they show as unavailable the moment the add-on stops. Without a broker the
states are written through the REST API instead; Home Assistant forgets those
at a restart, so they are written again every five minutes.

*Worked out, never stored.* Every value comes from the same functions the
screens use, so an entity and the overview cannot disagree.

*Nothing here may hold up a screen or stop the add-on.* The export runs in the
background; a broker that is down is retried with a growing wait of up to five
minutes and costs one line in the log.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import threading
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Final, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import __version__, feeders, overview, reminders
from app.backup import last_success
from app.breeding import countdown, incubating
from app.db import session_scope
from app.enums import FeederKind
from app.ha_client import SUPERVISOR_TOKEN_ENV, SUPERVISOR_URL, TIMEOUT_SECONDS
from app.i18n import get_timezone, local_text
from app.models import Colony, FeederSpecies
from app.settings import get_settings

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

DISCOVERY_PREFIX: Final[str] = "homeassistant"
TOPIC_ROOT: Final[str] = "herpkeeper"
AVAILABILITY_TOPIC: Final[str] = f"{TOPIC_ROOT}/status"
ONLINE: Final[str] = "online"
OFFLINE: Final[str] = "offline"
MQTT_SERVICE_URL: Final[str] = "http://supervisor/services/mqtt"
# How often everything is sent again, whether it changed or not.
REFRESH_SECONDS: Final[int] = 5 * 60
# How often the values are worked out, to send what changed.
CHECK_SECONDS: Final[int] = 60
MAX_RECONNECT_SECONDS: Final[int] = 5 * 60

DEVICE: Final[dict[str, Any]] = {
    "identifiers": ["herpkeeper"],
    "name": "HerpKeeper",
    "manufacturer": "HerpKeeper",
    "model": "Home Assistant add-on",
}


@dataclass(frozen=True)
class Entity:
    """One value Home Assistant is told about."""

    component: str
    object_id: str
    name: str
    state: str | None
    unit: str | None = None
    icon: str | None = None
    device_class: str | None = None
    state_class: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)

    @property
    def entity_id(self) -> str:
        """The id Home Assistant gives it."""
        return f"{self.component}.herpkeeper_{self.object_id}"

    @property
    def unique_id(self) -> str:
        """The id that keeps it the same entity across restarts and renames."""
        return f"herpkeeper_{self.object_id}"

    @property
    def state_topic(self) -> str:
        """Where its state is published."""
        return f"{TOPIC_ROOT}/{self.object_id}/state"

    @property
    def config_topic(self) -> str:
        """Where its discovery configuration is published."""
        return f"{DISCOVERY_PREFIX}/{self.component}/{TOPIC_ROOT}/{self.object_id}/config"

    def config(self) -> dict[str, Any]:
        """Return the discovery payload."""
        payload: dict[str, Any] = {
            "name": self.name,
            "unique_id": self.unique_id,
            "object_id": f"herpkeeper_{self.object_id}",
            "state_topic": self.state_topic,
            "availability_topic": AVAILABILITY_TOPIC,
            "payload_available": ONLINE,
            "payload_not_available": OFFLINE,
            "device": {**DEVICE, "sw_version": __version__},
        }
        if self.component == "binary_sensor":
            payload["payload_on"] = "ON"
            payload["payload_off"] = "OFF"
        for key, value in (
            ("unit_of_measurement", self.unit),
            ("icon", self.icon),
            ("device_class", self.device_class),
            ("state_class", self.state_class),
        ):
            if value is not None:
                payload[key] = value
        if self.attributes:
            payload["json_attributes_topic"] = f"{TOPIC_ROOT}/{self.object_id}/attributes"
        return payload

    @property
    def payload(self) -> str:
        """The state as MQTT carries it; an unknown one as HA's own word."""
        return "None" if self.state is None else self.state


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "x"


def entities(session: Session, now: datetime | None = None) -> list[Entity]:
    """Work out every entity's value from the records."""
    moment = now or datetime.now(UTC)
    today = moment.astimezone(get_timezone()).date()

    due, never = overview.feeding_due(session, today)
    found: list[Entity] = [
        Entity(
            component="sensor",
            object_id="feeding_due_today",
            name="Feeding due today",
            state=str(len(due) + len(never)),
            unit="animals",
            icon="mdi:food-drumstick",
            state_class="measurement",
        ),
        Entity(
            component="sensor",
            object_id="reminders_due",
            name="Reminders due",
            state=str(len(reminders.gather(session, moment))),
            icon="mdi:bell-ring",
            state_class="measurement",
        ),
    ]

    blocks, short = overview.feeder_stock(session, today)
    for block in blocks:
        for size in block.sizes:
            found.append(
                Entity(
                    component="sensor",
                    object_id=f"stock_{_slug(block.species.code)}_{_slug(size.item.size_code)}",
                    name=(
                        f"Stock {local_text(block.species.name_i18n)} "
                        f"{local_text(size.item.name_i18n)}"
                    ),
                    state=str(size.quantity),
                    unit="pcs",
                    icon="mdi:rodent" if block.species.kind is FeederKind.RODENT else "mdi:bug",
                    state_class="measurement",
                )
            )
    found.append(
        Entity(
            component="binary_sensor",
            object_id="low_stock",
            name="Feeder stock low",
            state="ON" if short else "OFF",
            device_class="problem",
            attributes={
                "sizes": [
                    f"{local_text(entry.species.name_i18n)} {local_text(entry.size.item.name_i18n)}"
                    for entry in short
                ]
            },
        )
    )

    kept = set(session.scalars(select(Colony.species_id).where(Colony.active.is_(True))))
    ages = [
        batch.age_days
        for species in session.scalars(
            select(FeederSpecies).where(FeederSpecies.kind == FeederKind.CRICKET)
        )
        if species.id in kept
        and (batch := feeders.oldest_live_batch(session, species.id, today=today)) is not None
    ]
    found.append(
        Entity(
            component="sensor",
            object_id="cricket_batch_age",
            name="Oldest cricket batch",
            state=str(max(ages)) if ages else None,
            unit="d",
            icon="mdi:timer-sand",
            state_class="measurement",
        )
    )

    windows = [
        left.days_to_first
        for left in (countdown(clutch, today) for clutch in incubating(session))
        if left.days_to_first is not None
    ]
    found.append(
        Entity(
            component="sensor",
            object_id="next_hatch",
            name="Next hatch",
            state=str(max(min(windows), 0)) if windows else None,
            unit="d",
            icon="mdi:egg",
        )
    )

    backup = last_success(session)
    finished = backup.finished_at if backup is not None else None
    found.append(
        Entity(
            component="sensor",
            object_id="last_backup",
            name="Last backup",
            state=finished.astimezone(UTC).isoformat() if finished is not None else None,
            device_class="timestamp",
            icon="mdi:database-check",
        )
    )
    return found


class Publisher(Protocol):
    """What the export needs from an MQTT client."""

    def publish(self, topic: str, payload: str, *, retain: bool) -> bool:
        """Publish one message; return whether it was handed to the broker."""
        ...


@dataclass
class Exporter:
    """Keeps Home Assistant's picture of the entities in step with the records."""

    publisher: Publisher
    sent_states: dict[str, str] = field(default_factory=dict)
    configured: set[str] = field(default_factory=set)
    last_full: datetime | None = None

    def push(self, found: list[Entity], now: datetime, *, everything: bool = False) -> int:
        """Publish what changed, or everything; return how many messages went."""
        full = (
            everything
            or self.last_full is None
            or (now - self.last_full).total_seconds() >= REFRESH_SECONDS
        )
        sent = 0
        live = {entity.config_topic for entity in found}
        for entity in found:
            announce = full or entity.config_topic not in self.configured
            if announce and self.publisher.publish(
                entity.config_topic, json.dumps(entity.config()), retain=True
            ):
                self.configured.add(entity.config_topic)
                sent += 1
            if full or self.sent_states.get(entity.state_topic) != entity.payload:
                if self.publisher.publish(entity.state_topic, entity.payload, retain=True):
                    self.sent_states[entity.state_topic] = entity.payload
                    sent += 1
                if entity.attributes and self.publisher.publish(
                    f"{TOPIC_ROOT}/{entity.object_id}/attributes",
                    json.dumps(entity.attributes),
                    retain=True,
                ):
                    sent += 1
        # A size nobody keeps any more: an empty retained config removes it.
        for topic in sorted(self.configured - live):
            if self.publisher.publish(topic, "", retain=True):
                self.configured.discard(topic)
                sent += 1
        if full:
            self.last_full = now
        return sent


def broker() -> dict[str, Any] | None:
    """Ask the Supervisor for the broker the Mosquitto add-on provides, if any."""
    token = os.environ.get(SUPERVISOR_TOKEN_ENV, "")
    if not token or get_settings().ha_url:
        return None
    request = urllib.request.Request(
        MQTT_SERVICE_URL,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        # 400 is the Supervisor's way of saying no broker is installed.
        _LOGGER.info("No MQTT broker offered by the Supervisor (%s)", error.code)
        return None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
        _LOGGER.warning("The Supervisor did not say where the broker is: %s", error)
        return None
    data = payload.get("data") if isinstance(payload, dict) else None
    return data if isinstance(data, dict) and data.get("host") else None


class RestPublisher:
    """Writes states straight into Home Assistant when there is no broker.

    Home Assistant forgets such states at a restart and gives them no device,
    which is why MQTT comes first. The topic names map onto entity ids.
    """

    def __init__(self) -> None:
        settings = get_settings()
        self._url = (settings.ha_url or SUPERVISOR_URL).rstrip("/")
        self._token = settings.ha_token or os.environ.get(SUPERVISOR_TOKEN_ENV, "")
        self._lock = threading.Lock()
        self._reported = False

    def write(self, entity: Entity) -> bool:
        """Write one entity's state and attributes."""
        if not self._token:
            return False
        attributes: dict[str, Any] = {
            "friendly_name": f"HerpKeeper {entity.name}",
            **entity.attributes,
        }
        for key, value in (
            ("unit_of_measurement", entity.unit),
            ("icon", entity.icon),
            ("device_class", entity.device_class),
            ("state_class", entity.state_class),
        ):
            if value is not None:
                attributes[key] = value
        state = entity.state
        if entity.component == "binary_sensor" and state is not None:
            state = state.lower()
        body = json.dumps(
            {"state": state if state is not None else "unknown", "attributes": attributes}
        )
        request = urllib.request.Request(  # noqa: S310 - the address is ours, not a user's
            f"{self._url}/api/states/{entity.entity_id}",
            data=body.encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
                response.read()
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            with self._lock:
                if not self._reported:
                    self._reported = True
                    _LOGGER.warning("Home Assistant did not take the entity states: %s", error)
            return False
        with self._lock:
            self._reported = False
        return True


class MqttPublisher:
    """A connection to the broker with a last will, reconnecting by itself.

    paho runs its own network thread; a publish while the connection is down
    returns False and the value is sent again on the next round.
    """

    def __init__(self, settings: dict[str, Any], client_id: str = "herpkeeper") -> None:
        # Imported here so a missing broker costs nothing at start-up.
        import paho.mqtt.client as mqtt

        self._mqtt = mqtt
        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2, client_id=client_id
        )
        if settings.get("username"):
            self._client.username_pw_set(settings["username"], settings.get("password") or None)
        if settings.get("ssl"):
            self._client.tls_set()
        self._client.will_set(AVAILABILITY_TOPIC, OFFLINE, qos=1, retain=True)
        self._client.reconnect_delay_set(min_delay=1, max_delay=MAX_RECONNECT_SECONDS)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._connected = threading.Event()
        self._host = str(settings["host"])
        self._port = int(settings.get("port") or 1883)

    def _on_connect(
        self, _client: object, _userdata: object, _flags: object, reason: object, _props: object
    ) -> None:
        if getattr(reason, "is_failure", False):
            _LOGGER.warning("The MQTT broker refused the connection: %s", reason)
            return
        self._client.publish(AVAILABILITY_TOPIC, ONLINE, qos=1, retain=True)
        self._connected.set()
        _LOGGER.info("Connected to the MQTT broker at %s:%s", self._host, self._port)

    def _on_disconnect(self, *_: object) -> None:
        if self._connected.is_set():
            _LOGGER.warning("Lost the MQTT broker; reconnecting")
        self._connected.clear()

    def start(self) -> None:
        """Connect in the background; paho keeps trying until it gets through."""
        self._client.connect_async(self._host, self._port, keepalive=60)
        self._client.loop_start()

    def stop(self) -> None:
        """Say goodbye properly, so the entities go unavailable at once."""
        if self._connected.is_set():
            info = self._client.publish(AVAILABILITY_TOPIC, OFFLINE, qos=1, retain=True)
            info.wait_for_publish(timeout=TIMEOUT_SECONDS)
        self._client.disconnect()
        self._client.loop_stop()

    @property
    def connected(self) -> bool:
        """Whether a publish would reach the broker now."""
        return self._connected.is_set()

    def publish(self, topic: str, payload: str, *, retain: bool) -> bool:
        """Hand one message to the broker."""
        if not self._connected.is_set():
            return False
        info = self._client.publish(topic, payload, qos=1, retain=retain)
        return info.rc == self._mqtt.MQTT_ERR_SUCCESS


def _found() -> list[Entity]:
    with session_scope() as session:
        return entities(session)


async def run(clock: Callable[[], datetime] | None = None) -> None:
    """Keep the entities in Home Assistant current, for as long as the add-on is up.

    MQTT when the Supervisor offers a broker, the REST API otherwise. Either
    way the values are worked out in a thread, so no screen waits for them.
    """
    now = clock or (lambda: datetime.now(UTC))
    offered = await asyncio.to_thread(broker)
    if offered is None:
        await _run_rest()
        return
    publisher = MqttPublisher(offered)
    publisher.start()
    exporter = Exporter(publisher)
    try:
        while True:
            try:
                found = await asyncio.to_thread(_found)
                await asyncio.to_thread(exporter.push, found, now())
            except asyncio.CancelledError:
                raise
            except Exception:
                _LOGGER.exception("Publishing the entities raised; carrying on")
            await asyncio.sleep(CHECK_SECONDS)
    finally:
        await asyncio.to_thread(publisher.stop)


async def _run_rest() -> None:
    writer = RestPublisher()
    _LOGGER.info("No MQTT broker: entity states go through the REST API every five minutes")
    while True:
        try:
            found = await asyncio.to_thread(_found)
            for entity in found:
                await asyncio.to_thread(writer.write, entity)
        except asyncio.CancelledError:
            raise
        except Exception:
            _LOGGER.exception("Writing the entity states raised; carrying on")
        await asyncio.sleep(REFRESH_SECONDS)
