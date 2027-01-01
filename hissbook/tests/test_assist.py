"""Records and questions from Home Assistant: names as spoken, a draft, and a yes."""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import assist, assist_listener, events, feeders, feeding
from app.db import session_scope
from app.enums import ColonyKind, EnclosureKind, EventType, StockReason
from app.models import (
    Animal,
    Colony,
    Enclosure,
    Event,
    FeederItem,
    FeederSpecies,
    Plant,
    Species,
)
from app.settings import get_settings

NOW = datetime.now(UTC).replace(microsecond=0)
YES = NOW + timedelta(seconds=6)


@pytest.fixture(autouse=True)
def _czech_and_empty(monkeypatch: pytest.MonkeyPatch, seeded_database: object) -> Iterator[None]:
    monkeypatch.setenv("HERPKEEPER_LANGUAGE", "cs")
    get_settings.cache_clear()
    assist.desk.clear()
    yield
    assist.desk.clear()
    get_settings.cache_clear()


def _add(session: Session, code: str, uid: str, name: str | None, place: str | None) -> int:
    species = session.scalar(select(Species).where(Species.code == code))
    assert species is not None
    home = None
    if place is not None:
        home = session.scalar(select(Enclosure).where(Enclosure.name == place))
        if home is None:
            home = Enclosure(name=place, kind=EnclosureKind.TERRARIUM)
            session.add(home)
            session.flush()
    animal = Animal(
        uid=uid, name=name, species_id=species.id, enclosure_id=home.id if home else None
    )
    session.add(animal)
    session.flush()
    return animal.id


@pytest.fixture
def herd() -> dict[str, int]:
    with session_scope() as session:
        return {
            "King": _add(session, "python_regius", "PR-0901", "King", "T2"),
            "Clever": _add(session, "python_regius", "PR-0902", "Clever", "T3"),
            "Safira": _add(session, "python_regius", "PR-0903", "Safira", None),
            "Hvezdicka": _add(session, "pogona_vitticeps", "PV-0901", "Hvězdička", "T1"),
            "Kaja": _add(session, "pogona_vitticeps", "PV-0902", "Kája", "T1"),
            "Kulik": _add(session, "stigmochelys_pardalis", "SP-0901", "Kulík", "Z1"),
            "Kulicka": _add(session, "stigmochelys_pardalis", "SP-0902", "Kulička", "Z1"),
        }


def _ask(action: str, at: datetime = NOW, **data: Any) -> dict[str, Any]:  # noqa: ANN401
    answer = assist.handle({"request_id": "r1", "action": action, **data}, at)
    json.dumps(answer)
    assert answer["request_id"] == "r1"
    return answer


def _count(kind: EventType | None = None) -> int:
    with session_scope() as session:
        query = select(func.count()).select_from(Event)
        return session.scalar(query.where(Event.type == kind) if kind else query) or 0


def _size(session: Session, feeder: str, size: str) -> FeederItem:
    item = session.scalar(
        select(FeederItem)
        .join(FeederSpecies, FeederSpecies.id == FeederItem.species_id)
        .where(FeederSpecies.code == feeder, FeederItem.size_code == size)
    )
    assert item is not None
    return item


@pytest.mark.parametrize(
    ("said", "meant"),
    [
        ("King", ["King"]),
        ("Kinga", ["King"]),
        ("Cleverovi", ["Clever"]),
        ("safiru", ["Safira"]),
        ("Safyra", ["Safira"]),
        ("Káju", ["Kája"]),
        ("hvezdicku", ["Hvězdička"]),
        ("Kulíka", ["Kulík"]),
        ("Kuličku", ["Kulička"]),
        ("PR-0902", ["Clever"]),
        ("agamy", ["Hvězdička", "Kája"]),
        ("želvy", ["Kulík", "Kulička"]),
        ("King, Káju", ["King", "Kája"]),
    ],
)
def test_a_name_is_understood_the_way_it_is_said(
    herd: dict[str, int], said: str, meant: list[str]
) -> None:
    with session_scope() as session:
        assert [row.name for row in assist.find_animals(session, said)] == meant


def test_an_unknown_name_is_answered_with_the_names_there_are(herd: dict[str, int]) -> None:
    answer = _ask("log", kind="weight", animals="Bohouš", grams=900)
    assert answer["ok"] is False
    assert answer["error"] == assist.E_UNKNOWN_ANIMAL
    assert "King" in answer["options"]
    assert _ask("log", kind="weight", grams=900)["error"] == assist.E_NO_ANIMAL


def test_a_weight_is_read_back_and_written_only_after_a_yes(herd: dict[str, int]) -> None:
    with session_scope() as session:
        king = session.get(Animal, herd["King"])
        events.record(
            session,
            EventType.WEIGHT,
            animal=king,
            payload={"grams": 880},
            ts=NOW - timedelta(days=20),
        )
    before = _count()

    draft = _ask("log", kind="weight", animals="Kinga", grams="912", user="Pepča")
    assert draft["ok"] is True
    entry = draft["entries"][0]
    assert (entry["name"], entry["grams"], entry["last"]["grams"]) == ("King", 912, 880)
    assert "doubtful" not in entry
    assert _count() == before

    written = _ask("confirm", YES, draft=draft["draft"])
    assert written["written"] is True
    with session_scope() as session:
        event = events.latest(session, herd["King"], EventType.WEIGHT)
        assert event is not None
        assert (event.payload["grams"], event.user) == (912, "Pepča")
    assert _ask("confirm", YES, draft=draft["draft"])["error"] == assist.E_CODE
    assert _count() == before + 1


def test_a_yes_in_the_same_breath_is_not_a_yes(herd: dict[str, int]) -> None:
    draft = _ask("log", kind="weight", animals="King", grams=912)["draft"]
    assert _ask("confirm", NOW + timedelta(seconds=1), draft=draft)["error"] == assist.E_TOO_SOON
    assert _count() == 0
    assert _ask("confirm", YES, draft=draft)["ok"] is True


def test_a_draft_does_not_wait_for_ever_and_can_be_dropped(herd: dict[str, int]) -> None:
    late = _ask("log", kind="weight", animals="King", grams=912)["draft"]
    assert _ask("confirm", NOW + timedelta(minutes=4), draft=late)["error"] == assist.E_CODE
    dropped = _ask("log", kind="weight", animals="King", grams=912)["draft"]
    assert _ask("cancel", draft=dropped)["cancelled"] is True
    assert _ask("confirm", YES, draft=dropped)["error"] == assist.E_CODE
    assert _count() == 0


def test_a_weight_with_an_extra_zero_is_flagged_and_nonsense_is_refused(
    herd: dict[str, int],
) -> None:
    first = _ask("log", kind="weight", animals="King", grams=900)["draft"]
    _ask("confirm", YES, draft=first)
    later = YES + timedelta(minutes=1)
    assert _ask("log", later, kind="weight", animals="King", grams=9000)["entries"][0]["doubtful"]
    assert _ask("log", kind="weight", animals="King", grams=0)["error"] == events.REASON_WEIGHT
    assert _ask("log", kind="weight", animals="King", grams="hodně")["error"] == assist.E_VALUE
    assert _ask("log", kind="weight", animals="King")["error"] == assist.E_VALUE


def test_a_length_keeps_the_measure_the_animal_is_measured_by(herd: dict[str, int]) -> None:
    with session_scope() as session:
        events.record(
            session,
            EventType.LENGTH,
            animal=session.get(Animal, herd["Kaja"]),
            payload={"mm": 180, "measure": "svl"},
            ts=NOW - timedelta(days=30),
        )
    entry = _ask("log", kind="length", animals="Kája", mm=195)["entries"][0]
    assert (entry["mm"], entry["measure"], entry["last"]["mm"]) == (195, "svl", 180)
    assert _ask("log", kind="length", animals="King", mm=950)["entries"][0]["measure"] == "total"


def test_a_feed_comes_off_the_stock_and_an_undo_puts_it_back(herd: dict[str, int]) -> None:
    with session_scope() as session:
        species = session.scalar(
            select(FeederSpecies).where(FeederSpecies.code == "mastomys_natalensis")
        )
        assert species is not None
        colony = Colony(
            name="M",
            kind=ColonyKind.RODENT_GROWOUT,
            species_id=species.id,
            founded_at=NOW.date() - timedelta(days=200),
            active=True,
        )
        session.add(colony)
        session.flush()
        colony_id = colony.id
        feeders.add_litter(session, colony, NOW.date() - timedelta(days=16), 7)

    def left() -> int:
        with session_scope() as session:
            return sum(
                row.remaining
                for row in feeders.litters_of(
                    session, colony_id, None, NOW.date(), include_spent=True
                )
            )

    draft = _ask("log", kind="feed", animals="Kinga", food="mastomyš", count=2)
    if draft["ok"] is False:
        # Several sizes fit and one of them is in stock: that one is meant.
        pytest.fail(str(draft))
    entry = draft["entries"][0]
    assert entry["from_stock"] is True
    assert entry["count"] == 2
    assert entry["food"].startswith("Mastomyš")
    assert left() == 7
    _ask("confirm", YES, draft=draft["draft"])
    assert left() == 5

    # The next one needs no food said: it is the same again.
    again = _ask("log", YES, kind="feed", animals="King", outcome="refused")
    assert again["entries"][0]["food"] == entry["food"]
    assert again["entries"][0]["outcome"] == "refused"

    undone = _ask("undo", YES + timedelta(minutes=1))
    assert undone["entries"][0]["name"] == "King"
    assert left() == 7
    assert _ask("undo", YES + timedelta(minutes=2))["error"] == assist.E_NOTHING_TO_UNDO


def test_an_old_record_is_not_taken_back(herd: dict[str, int]) -> None:
    draft = _ask("log", kind="shed", animals="King")["draft"]
    _ask("confirm", YES, draft=draft)
    assert _ask("undo", YES + timedelta(minutes=11))["error"] == assist.E_NOTHING_TO_UNDO
    assert _count(EventType.SHED) == 1


def test_dragons_get_a_salad_in_one_sentence(herd: dict[str, int]) -> None:
    draft = _ask("log", kind="feed", animals="agamy", food="polníček", dusted=["calcium"])
    assert draft["ok"] is True, draft
    assert [row["name"] for row in draft["entries"]] == ["Hvězdička", "Kája"]
    assert all("olníček" in row["food"] for row in draft["entries"])
    assert all(row["dusted"] == ["calcium"] for row in draft["entries"])
    _ask("confirm", YES, draft=draft["draft"])
    assert _count(EventType.FEED) == 2
    with session_scope() as session:
        event = events.latest(session, herd["Kaja"], EventType.FEED)
        assert event is not None
        plant = session.get(Plant, event.payload["plant_ids"][0])
        assert plant is not None
        assert "olníček" in plant.name_i18n["cs"]


def test_what_the_diet_rules_out_is_not_understood_as_food(herd: dict[str, int]) -> None:
    answer = _ask("log", kind="feed", animals="Kulík", food="myš")
    assert answer["ok"] is False
    assert answer["error"] == assist.E_UNKNOWN_FOOD
    assert answer["options"]


def test_a_first_feed_has_to_say_what_it_was(herd: dict[str, int]) -> None:
    answer = _ask("log", kind="feed", animals="King")
    assert answer["error"] == assist.E_NO_FOOD
    several = _ask("log", kind="feed", animals="King", food="potkan")
    assert several["error"] == assist.E_SIZE
    assert len(several["options"]) > 1


def test_a_feed_left_overnight_is_settled_not_written_twice(herd: dict[str, int]) -> None:
    with session_scope() as session:
        king = session.get(Animal, herd["King"])
        assert king is not None
        species = session.get(Species, king.species_id)
        assert species is not None
        item = _size(session, "mus_musculus", "pinky")
        feeding.feed(
            session,
            king,
            species,
            {"pending": True, "count": 1},
            source=f"item:{item.id}",
            now=NOW - timedelta(hours=10),
        )
    assert _ask("due")["to_confirm"] == ["King"]
    draft = _ask("log", kind="feed", animals="King", outcome="taken")
    assert draft["entries"][0]["outcome"] == "taken"
    assert _ask("due")["to_confirm"] == ["King"]
    _ask("confirm", YES, draft=draft["draft"])
    assert _count(EventType.FEED) == 1
    assert _ask("due")["to_confirm"] == []


def test_water_is_written_once_for_the_place(herd: dict[str, int]) -> None:
    draft = _ask("log", kind="water", animals="Hvězdička, Kája")
    assert [row["place"] for row in draft["entries"]] == ["T1"]
    assert sorted(draft["entries"][0]["residents"]) == ["Hvězdička", "Kája"]
    _ask("confirm", YES, draft=draft["draft"])
    assert _count(EventType.WATER) == 1
    assert _ask("log", kind="water", animals="Safira")["error"] == assist.E_NO_PLACE
    full = _ask("log", kind="cleaning", animals="King", scope="full")
    assert full["entries"][0]["scope"] == "full"


def test_a_record_for_another_day_and_one_from_the_future(herd: dict[str, int]) -> None:
    day = (NOW - timedelta(days=2)).date().isoformat()
    draft = _ask("log", kind="shed", animals="King", when=day, complete=False)
    assert draft["entries"][0]["complete"] is False
    _ask("confirm", YES, draft=draft["draft"])
    look = _ask("status", animals="King")["animals"][0]
    assert look["last_shed"]["date"] == day
    future = (NOW + timedelta(days=2)).date().isoformat()
    assert _ask("log", kind="shed", animals="King", when=future)["error"] == events.REASON_WHEN


def test_questions_are_answered(herd: dict[str, int]) -> None:
    for kind, data in (("weight", {"grams": 900}), ("feed", {"food": "dospělá myš"})):
        draft = _ask("log", kind=kind, animals="King", **data)
        assert draft["ok"] is True, draft
        assert _ask("confirm", YES, draft=draft["draft"])["ok"] is True
    look = _ask("status", animals="Kinga")["animals"][0]
    assert look["weight"]["grams"] == 900
    assert look["last_meal"]["food"].startswith("Myš")
    assert look["since_then"] is None
    assert look["feed_in_days"] > 0
    due = _ask("due")
    assert "Clever" in due["never_fed"]
    assert len(_ask("animals")["animals"]) == 7


def test_what_is_not_understood_is_said_so() -> None:
    assert _ask("dance")["error"] == assist.E_ACTION
    assert _ask("log", kind="dance", animals="King")["error"] == assist.E_KIND
    assert assist.handle({})["ok"] is False


def test_a_failure_is_answered_too(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(data: dict[str, Any], now: datetime) -> dict[str, Any]:
        raise RuntimeError("boom")

    monkeypatch.setitem(assist.ACTIONS, "due", broken)
    assert _ask("due") == {"request_id": "r1", "ok": False, "error": assist.E_BROKEN}


def test_a_request_is_heard_and_answered_over_the_websocket(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from websockets.asyncio.server import serve

    heard: list[dict[str, Any]] = []
    done = asyncio.Event()

    async def home_assistant(socket: Any) -> None:  # noqa: ANN401
        await socket.send(json.dumps({"type": "auth_required"}))
        assert json.loads(await socket.recv())["access_token"] == "secret"  # noqa: S105
        await socket.send(json.dumps({"type": "auth_ok"}))
        asked = json.loads(await socket.recv())
        assert asked["event_type"] == assist_listener.REQUEST
        await socket.send(json.dumps({"id": asked["id"], "type": "result", "success": True}))
        event = {"data": {"request_id": "abc", "action": "animals"}}
        await socket.send(json.dumps({"id": asked["id"], "type": "event", "event": event}))
        heard.append(json.loads(await socket.recv()))
        done.set()

    async def scenario() -> None:
        async with serve(home_assistant, "127.0.0.1", 0) as server:
            port = next(iter(server.sockets)).getsockname()[1]
            monkeypatch.setenv("HERPKEEPER_HA_URL", f"http://127.0.0.1:{port}")
            monkeypatch.setenv("HERPKEEPER_HA_TOKEN", "secret")
            get_settings.cache_clear()
            task = asyncio.create_task(assist_listener.run())
            await asyncio.wait_for(done.wait(), timeout=10)
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    asyncio.run(scenario())
    assert heard[0]["type"] == "fire_event"
    assert heard[0]["event_type"] == assist_listener.RESPONSE
    assert heard[0]["event_data"] == {"request_id": "abc", "ok": True, "animals": []}


def test_an_insect_eater_is_fed_by_the_everyday_word(herd: dict[str, int]) -> None:
    with session_scope() as session:
        cricket = session.scalar(
            select(FeederSpecies).where(FeederSpecies.code == "acheta_domesticus")
        )
        assert cricket is not None
        colony = Colony(
            name="C",
            kind=ColonyKind.CRICKET_STORAGE,
            species_id=cricket.id,
            founded_at=NOW.date() - timedelta(days=20),
            active=True,
        )
        session.add(colony)
        session.flush()
        item = session.scalar(
            select(FeederItem)
            .where(FeederItem.species_id == cricket.id)
            .order_by(FeederItem.sort_order)
        )
        assert item is not None
        feeders.record(session, colony, item, 50, StockReason.HARVEST, ts=NOW)
    draft = _ask("log", kind="feed", animals="Káju", food="cvrčci", count=8)
    assert draft["ok"] is True, draft
    entry = draft["entries"][0]
    assert entry["food"].startswith("Cvrček")
    assert (entry["count"], entry["from_stock"]) == (8, True)
