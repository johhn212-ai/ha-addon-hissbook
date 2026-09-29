"""Entities for Home Assistant: what they say, and how they reach it.

A fake broker stands in for Mosquitto and a fake urlopen for the REST API, so
nothing leaves the test run. The data is synthetic.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import events as log
from app import ha_export
from app.enums import AnimalStatus, ColonyKind, EventType
from app.models import Animal, Colony, FeederItem, FeederSpecies, Litter, Species
from app.settings import get_settings

NOW = datetime(2026, 10, 12, 7, 0, tzinfo=UTC)


class Broker:
    """Remembers every message, and can be made to refuse them."""

    def __init__(self, *, up: bool = True) -> None:
        self.up = up
        self.messages: list[tuple[str, str, bool]] = []

    def publish(self, topic: str, payload: str, *, retain: bool) -> bool:
        if not self.up:
            return False
        self.messages.append((topic, payload, retain))
        return True

    def topics(self) -> list[str]:
        return [topic for topic, _, _ in self.messages]


def _by_id(found: list[ha_export.Entity]) -> dict[str, ha_export.Entity]:
    return {entity.object_id: entity for entity in found}


def _python(session: Session, uid: str, fed_days_ago: int) -> Animal:
    species = session.scalar(select(Species).where(Species.code == "python_regius"))
    assert species is not None
    animal = Animal(uid=uid, species_id=species.id, status=AnimalStatus.BREEDING)
    session.add(animal)
    session.flush()
    log.record(
        session,
        EventType.FEED,
        animal=animal,
        payload={"accepted": "true", "food_group": "rodent", "count": "1"},
        ts=NOW - timedelta(days=fed_days_ago),
    )
    return animal


def _mice(session: Session, born: int, min_stock: int) -> FeederItem:
    feeder = session.scalar(
        select(FeederSpecies).where(FeederSpecies.code == "mastomys_natalensis")
    )
    assert feeder is not None
    colony = Colony(
        name="A",
        kind=ColonyKind.RODENT_GROWOUT,
        species_id=feeder.id,
        founded_at=NOW.date() - timedelta(days=100),
        active=True,
    )
    session.add(colony)
    session.flush()
    session.add(
        Litter(colony_id=colony.id, born_date=NOW.date() - timedelta(days=16), count_born=born)
    )
    hopper = session.scalar(
        select(FeederItem).where(
            FeederItem.species_id == feeder.id, FeederItem.size_code == "hopper"
        )
    )
    assert hopper is not None
    hopper.min_stock = min_stock
    session.flush()
    return hopper


def test_the_entities_say_what_the_overview_says(seeded_session: Session) -> None:
    _python(seeded_session, "T-0001", fed_days_ago=60)
    _python(seeded_session, "T-0002", fed_days_ago=1)
    _mice(seeded_session, born=3, min_stock=5)

    found = _by_id(ha_export.entities(seeded_session, NOW))

    assert found["feeding_due_today"].state == "1"
    assert found["stock_mastomys_natalensis_hopper"].state == "3"
    assert found["low_stock"].state == "ON"
    assert found["low_stock"].attributes["sizes"]
    assert found["cricket_batch_age"].state is None
    assert found["next_hatch"].state is None
    assert found["last_backup"].device_class == "timestamp"


def test_discovery_names_a_device_and_an_availability_topic(seeded_session: Session) -> None:
    entity = _by_id(ha_export.entities(seeded_session, NOW))["feeding_due_today"]

    config = entity.config()

    assert entity.config_topic == "homeassistant/sensor/herpkeeper/feeding_due_today/config"
    assert config["unique_id"] == "herpkeeper_feeding_due_today"
    assert config["state_topic"] == "herpkeeper/feeding_due_today/state"
    assert config["availability_topic"] == ha_export.AVAILABILITY_TOPIC
    assert config["device"]["identifiers"] == ["herpkeeper"]
    assert config["device"]["name"] == "HerpKeeper"


def test_a_round_sends_what_changed_and_everything_every_five_minutes(
    seeded_session: Session,
) -> None:
    broker = Broker()
    exporter = ha_export.Exporter(broker)
    found = ha_export.entities(seeded_session, NOW)

    first = exporter.push(found, NOW)
    quiet = exporter.push(found, NOW + timedelta(minutes=1))
    _python(seeded_session, "T-0001", fed_days_ago=60)
    changed = exporter.push(ha_export.entities(seeded_session, NOW), NOW + timedelta(minutes=2))
    full = exporter.push(found, NOW + timedelta(minutes=7))

    assert first >= 2 * len(found)
    assert quiet == 0
    # The animals due to be fed, and the reminders due, which now include it.
    assert changed == 2
    assert full >= 2 * len(found)
    assert all(retain for _, _, retain in broker.messages)


def test_nothing_is_marked_sent_while_the_broker_is_down(seeded_session: Session) -> None:
    broker = Broker(up=False)
    exporter = ha_export.Exporter(broker)
    found = ha_export.entities(seeded_session, NOW)

    exporter.push(found, NOW)
    broker.up = True
    again = exporter.push(found, NOW + timedelta(minutes=1))

    assert again >= 2 * len(found)


def test_a_size_nobody_keeps_any_more_is_removed(seeded_session: Session) -> None:
    broker = Broker()
    exporter = ha_export.Exporter(broker)
    _mice(seeded_session, born=3, min_stock=0)
    exporter.push(ha_export.entities(seeded_session, NOW), NOW)
    stocked = [topic for topic in exporter.configured if "stock_mastomys_natalensis" in topic]
    for litter in seeded_session.scalars(select(Litter)):
        seeded_session.delete(litter)
    seeded_session.flush()
    for colony in seeded_session.scalars(select(Colony)):
        seeded_session.delete(colony)
    seeded_session.flush()

    exporter.push(ha_export.entities(seeded_session, NOW), NOW + timedelta(minutes=1))

    removed = [topic for topic, payload, _ in broker.messages if payload == "" and topic in stocked]
    assert sorted(removed) == sorted(stocked)


def test_without_a_broker_the_states_are_written_through_rest(
    seeded_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HERPKEEPER_HA_URL", "http://ha.invalid:8123")
    monkeypatch.setenv("HERPKEEPER_HA_TOKEN", "synthetic-token")
    get_settings.cache_clear()
    seen: list[dict[str, Any]] = []

    class Answer:
        def __enter__(self) -> Answer:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def read(self) -> bytes:
            return b"{}"

    def fake_urlopen(request: Any, timeout: float) -> Answer:  # noqa: ANN401
        seen.append({"url": request.full_url, "body": json.loads(request.data), "t": timeout})
        return Answer()

    monkeypatch.setattr(ha_export.urllib.request, "urlopen", fake_urlopen)
    try:
        writer = ha_export.RestPublisher()
        entity = _by_id(ha_export.entities(seeded_session, NOW))["low_stock"]
        assert writer.write(entity)
    finally:
        get_settings.cache_clear()

    assert seen[0]["url"] == "http://ha.invalid:8123/api/states/binary_sensor.herpkeeper_low_stock"
    assert seen[0]["body"]["state"] == "off"
    assert seen[0]["body"]["attributes"]["device_class"] == "problem"


def test_the_supervisor_without_a_broker_means_no_broker(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    get_settings.cache_clear()

    assert ha_export.broker() is None


def test_a_publish_before_the_broker_answers_is_refused_not_raised() -> None:
    # Built but never started: nothing touches the network.
    publisher = ha_export.MqttPublisher(
        {"host": "broker.invalid", "port": 1883, "username": "u", "password": "p"}
    )

    assert not publisher.connected
    assert publisher.publish("herpkeeper/x/state", "1", retain=True) is False
