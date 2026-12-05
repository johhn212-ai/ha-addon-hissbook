"""Reminders: worked out from the records, written by the keeper, sent once.

Everything here is synthetic. The clock is fixed in Prague time, so what counts
as morning does not depend on when the tests run.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app import events as log
from app import notify, reminders
from app.db import get_engine, session_scope
from app.enums import AnimalStatus, EventType, ReminderKind
from app.i18n import local_today
from app.ingress import CSRF_COOKIE
from app.migrate import build_config, upgrade_to_head
from app.models import Animal, Reminder, SentNotice, Species
from app.seeding import load_seed
from app.settings import get_settings
from tests.conftest import ClientFactory

ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
# 09:00 in Prague on a day in autumn: after the morning time.
MORNING = datetime(2026, 10, 12, 7, 0, tzinfo=UTC)
# 03:00 in Prague the same night: before it.
NIGHT = datetime(2026, 10, 12, 1, 0, tzinfo=UTC)


@pytest.fixture
def notifying(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("HERPKEEPER_NOTIFY_SERVICE", "notify.mobile_app_test")
    monkeypatch.setenv("HERPKEEPER_TIMEZONE", "Europe/Prague")
    monkeypatch.setenv("HERPKEEPER_NOTIFY_TIME", "08:00")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class Outbox:
    """Stands in for Home Assistant and remembers what it was handed."""

    def __init__(self, *, ok: bool = True) -> None:
        self.ok = ok
        self.sent: list[tuple[str, str]] = []

    def __call__(self, title: str, message: str) -> notify.Sent:
        self.sent.append((title, message))
        return notify.Sent(ok=self.ok, reason=None if self.ok else notify.REASON_FAILED)


def _species(session: Session, code: str = "python_regius") -> Species:
    found = session.scalar(select(Species).where(Species.code == code))
    assert found is not None
    return found


def _animal(session: Session, uid: str = "T-0001", *, created_at: datetime | None = None) -> Animal:
    animal = Animal(
        uid=uid,
        name="Test",
        species_id=_species(session).id,
        status=AnimalStatus.BREEDING,
        created_at=created_at or MORNING - timedelta(days=5),
    )
    session.add(animal)
    session.flush()
    return animal


def _fed(session: Session, animal: Animal, days_ago: int) -> None:
    log.record(
        session,
        EventType.FEED,
        animal=animal,
        payload={"accepted": "true", "food_group": "rodent", "count": "1"},
        ts=MORNING - timedelta(days=days_ago),
    )


def _keys(session: Session) -> set[str]:
    return set(session.scalars(select(SentNotice.key)))


def test_a_hungry_animal_is_due_and_a_fed_one_is_not(
    seeded_session: Session, notifying: None
) -> None:
    hungry = _animal(seeded_session, "T-0001")
    full = _animal(seeded_session, "T-0002")
    _fed(seeded_session, hungry, 30)
    _fed(seeded_session, full, 1)

    notices = reminders.gather(seeded_session, MORNING)

    fed = [notice for notice in notices if notice.topic is reminders.Topic.FEED]
    assert [notice.params["animal_id"] for notice in fed] == [hungry.id]
    assert fed[0].held


def test_one_notification_carries_everything_and_goes_once(
    seeded_session: Session, notifying: None
) -> None:
    for number in range(3):
        _fed(seeded_session, _animal(seeded_session, f"T-000{number}"), 30)
    outbox = Outbox()

    first = reminders.dispatch(seeded_session, MORNING, sender=outbox)
    second = reminders.dispatch(seeded_session, MORNING + timedelta(hours=1), sender=outbox)

    assert first.sent == 3
    assert second.sent == 0
    assert len(outbox.sent) == 1
    title, message = outbox.sent[0]
    assert title
    assert message.count("•") == 3


def test_nothing_worked_out_goes_at_night(seeded_session: Session, notifying: None) -> None:
    _fed(seeded_session, _animal(seeded_session), 30)
    outbox = Outbox()

    night = reminders.dispatch(seeded_session, NIGHT, sender=outbox)
    morning = reminders.dispatch(seeded_session, MORNING, sender=outbox)

    assert night.sent == 0
    assert morning.sent == 1


def test_a_reminder_the_keeper_set_goes_at_its_own_time(
    seeded_session: Session, notifying: None
) -> None:
    reminder = Reminder(kind=ReminderKind.CUSTOM, due_at=NIGHT - timedelta(minutes=5), note="Vet")
    seeded_session.add(reminder)
    seeded_session.flush()
    outbox = Outbox()

    result = reminders.dispatch(seeded_session, NIGHT, sender=outbox)

    assert result.sent == 1
    assert "Vet" in outbox.sent[0][1]
    assert reminder.notified_at == NIGHT


def test_a_failed_send_is_tried_again(seeded_session: Session, notifying: None) -> None:
    _fed(seeded_session, _animal(seeded_session), 30)

    failed = reminders.dispatch(seeded_session, MORNING, sender=Outbox(ok=False))
    again = reminders.dispatch(seeded_session, MORNING, sender=Outbox())

    assert failed.sent == 0
    assert failed.reason == notify.REASON_FAILED
    assert again.sent == 1


def test_without_a_service_nothing_is_sent_or_recorded(seeded_session: Session) -> None:
    _fed(seeded_session, _animal(seeded_session), 30)
    outbox = Outbox()

    result = reminders.dispatch(seeded_session, MORNING, sender=outbox)

    assert result.reason == notify.REASON_OFF
    assert outbox.sent == []
    assert _keys(seeded_session) == set()
    # The panel shows it all the same.
    assert reminders.gather(seeded_session, MORNING)


def test_a_repeating_reminder_moves_on_and_goes_again(
    seeded_session: Session, notifying: None
) -> None:
    due = MORNING - timedelta(days=1)
    reminder = Reminder(kind=ReminderKind.CUSTOM, due_at=due, repeat_days=7, note="Bath")
    seeded_session.add(reminder)
    seeded_session.flush()
    reminders.dispatch(seeded_session, MORNING, sender=Outbox())

    reminders.complete(reminder, MORNING)
    later = reminders.dispatch(seeded_session, due + timedelta(days=7), sender=Outbox())

    assert reminder.due_at == due + timedelta(days=7)
    assert reminder.done_at is None
    assert later.sent == 1


def test_a_repeat_skips_the_turns_already_past(seeded_session: Session) -> None:
    due = MORNING - timedelta(days=20)
    reminder = Reminder(kind=ReminderKind.CUSTOM, due_at=due, repeat_days=7, note="Bath")

    reminders.complete(reminder, MORNING)

    assert reminder.due_at == due + timedelta(days=21)


def test_a_one_off_reminder_is_done_for_good(seeded_session: Session) -> None:
    reminder = Reminder(kind=ReminderKind.CUSTOM, due_at=MORNING, note="Order a tube")

    reminders.complete(reminder, MORNING)

    assert reminder.done_at == MORNING


def test_an_animal_weighed_long_ago_is_due_for_the_scale(
    seeded_session: Session, notifying: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HERPKEEPER_WEIGH_EVERY_DAYS", "30")
    get_settings.cache_clear()
    old = _animal(seeded_session, "T-0001")
    new = _animal(seeded_session, "T-0002")
    log.record(
        seeded_session,
        EventType.WEIGHT,
        animal=old,
        payload={"grams": 900},
        ts=MORNING - timedelta(days=40),
    )

    weigh = [
        notice.params["animal_id"]
        for notice in reminders.gather(seeded_session, MORNING)
        if notice.topic is reminders.Topic.WEIGH
    ]

    assert weigh == [old.id]
    assert new.id not in weigh


def test_weighing_reminders_can_be_switched_off(
    seeded_session: Session, notifying: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HERPKEEPER_WEIGH_EVERY_DAYS", "0")
    get_settings.cache_clear()
    _animal(seeded_session, created_at=MORNING - timedelta(days=400))

    topics = {notice.topic for notice in reminders.gather(seeded_session, MORNING)}

    assert reminders.Topic.WEIGH not in topics


def test_a_long_round_says_how_many_more(seeded_session: Session) -> None:
    notices = [
        reminders.Notice(key=f"k{n}", topic=reminders.Topic.FEED, line=f"line {n}", route="x")
        for n in range(reminders.MAX_LINES + 3)
    ]

    _title, message = reminders.compose(notices)

    assert message.count("•") == reminders.MAX_LINES
    assert "3" in message.splitlines()[-1]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("notify.mobile_app_pixel", "mobile_app_pixel"),
        ("  Mobile_App_Pixel ", "mobile_app_pixel"),
        ("", None),
        ("notify.", None),
    ],
)
def test_the_service_name_is_read_either_way(raw: str, expected: str | None) -> None:
    assert notify.service_name(raw) == expected


def test_a_service_name_home_assistant_cannot_have_is_not_called(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HERPKEEPER_NOTIFY_SERVICE", "mobile app")
    get_settings.cache_clear()
    try:
        result = notify.send("t", "m")
    finally:
        get_settings.cache_clear()

    assert result.reason == notify.REASON_BAD_NAME


def test_the_notification_is_posted_with_a_link_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HERPKEEPER_NOTIFY_SERVICE", "mobile_app_test")
    monkeypatch.setenv("HERPKEEPER_HA_URL", "http://ha.invalid:8123")
    monkeypatch.setenv("HERPKEEPER_HA_TOKEN", "synthetic-token")
    get_settings.cache_clear()
    seen: dict[str, Any] = {}

    class Answer:
        def __enter__(self) -> Answer:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def read(self) -> bytes:
            return b"[]"

    def fake_urlopen(request: Any, timeout: float) -> Answer:  # noqa: ANN401
        seen["url"] = request.full_url
        seen["body"] = request.data
        seen["timeout"] = timeout
        return Answer()

    monkeypatch.setattr(notify.urllib.request, "urlopen", fake_urlopen)
    try:
        result = notify.send("Title", "Message", link="/api/hassio_ingress/abc/")
    finally:
        get_settings.cache_clear()

    assert result.ok
    assert seen["url"] == "http://ha.invalid:8123/api/services/notify/mobile_app_test"
    assert b'"clickAction": "/api/hassio_ingress/abc/"' in seen["body"]
    assert seen["timeout"] == notify.TIMEOUT_SECONDS


def _post(client: Any, url: str, payload: dict[str, str]) -> Any:  # noqa: ANN401
    client.get("/")
    token = client.cookies[CSRF_COOKIE]
    return client.post(url, data={**payload, "csrf_token": token}, follow_redirects=False)


def test_the_screen_lists_what_is_due_and_takes_a_new_reminder(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        with session_scope() as session:
            animal = _animal(session)
            _fed(session, animal, 60)
            animal_id = animal.id
        tomorrow = (local_today() + timedelta(days=1)).isoformat()

        created = _post(
            client,
            "/reminders",
            {"text": "Vet check", "day": tomorrow, "at": "10:30", "animal_id": str(animal_id)},
        )
        page = client.get("/reminders")

    assert created.status_code == HTTPStatus.SEE_OTHER
    assert "Due now" in page.text
    assert "Feed T-0001 Test" in page.text
    assert "Vet check" in page.text
    assert "No notify service is set" in page.text
    with session_scope() as session:
        stored = session.scalar(select(Reminder))
        assert stored is not None
        assert stored.animal_id == animal_id
        assert stored.note == "Vet check"


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({"text": "", "day": "2026-10-12"}, "Say what the reminder is about"),
        ({"text": "x", "day": "not a day"}, "Pick the day it is due."),
        ({"text": "x", "day": "2026-10-12", "at": "25:00"}, "A time is written as hours"),
        ({"text": "x", "day": "2026-10-12", "repeat_days": "0"}, "Repeat every 1 to 365 days"),
        ({"text": "x", "day": "2026-10-12", "animal_id": "999"}, "Pick an animal from the list"),
    ],
)
def test_a_reminder_that_is_not_whole_is_not_stored(
    build_client: ClientFactory, payload: dict[str, str], message: str
) -> None:
    with build_client(env=ENGLISH) as client:
        response = _post(client, "/reminders", payload)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert message in response.text
    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(Reminder)) == 0


def test_done_and_delete_from_the_screen(build_client: ClientFactory) -> None:
    with build_client(env=ENGLISH) as client:
        with session_scope() as session:
            once = Reminder(kind=ReminderKind.CUSTOM, due_at=datetime.now(UTC), note="Once")
            gone = Reminder(kind=ReminderKind.CUSTOM, due_at=datetime.now(UTC), note="Gone")
            session.add_all([once, gone])
            session.flush()
            once_id, gone_id = once.id, gone.id

        _post(client, f"/reminders/{once_id}/done", {})
        _post(client, f"/reminders/{gone_id}/delete", {})
        again = _post(client, f"/reminders/{once_id}/done", {})

    assert again.status_code == HTTPStatus.NOT_FOUND
    with session_scope() as session:
        done = session.get(Reminder, once_id)
        assert done is not None
        assert done.done_at is not None
        assert session.get(Reminder, gone_id) is None


def test_a_test_notification_without_a_service_says_what_to_set(
    build_client: ClientFactory,
) -> None:
    with build_client(env=ENGLISH) as client:
        response = _post(client, "/reminders/test", {})
        page = client.get(response.headers["location"])

    assert response.headers["location"].endswith("?test=off")
    assert "Put its name, such as mobile_app_your_phone" in page.text


def test_the_reminder_table_goes_back_keeping_what_it_can(isolated_database: Path) -> None:
    upgrade_to_head()
    engine = get_engine()
    with session_scope() as session:
        load_seed(session)
        animal = _animal(session)
        session.add_all(
            [
                Reminder(kind=ReminderKind.CUSTOM, due_at=MORNING, note="About nothing"),
                Reminder(
                    kind=ReminderKind.CUSTOM, due_at=MORNING, note="About one", animal_id=animal.id
                ),
            ]
        )

    command.downgrade(build_config(engine), "0011")
    with engine.connect() as connection:
        kept = connection.execute(text("SELECT note FROM reminder")).scalars().all()
        sent = connection.execute(
            text("SELECT count(*) FROM sqlite_master WHERE name = 'sent_notice'")
        ).scalar_one()
    upgrade_to_head()
    with engine.connect() as connection:
        back = connection.execute(text("SELECT note FROM reminder")).scalars().all()

    assert kept == ["About one"]
    assert sent == 0
    assert back == ["About one"]
