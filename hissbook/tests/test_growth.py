"""Growth against the usual band: the rules, the shipped curve and the screens."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
import yaml
from sqlalchemy import select

from app import growth
from app.catalogue_source import DATA_DIR
from app.db import session_scope
from app.enums import AnimalStatus, EventType, HatchPrecision, LengthMeasure
from app.events import Weighing, record
from app.growth import Finding, Verdict
from app.models import Animal, Species
from tests.conftest import ClientFactory

DRAGON = "pogona_vitticeps"
HATCHED = date(2026, 6, 1)
ENGLISH = {"HERPKEEPER_LANGUAGE": "en"}
CZECH = {"HERPKEEPER_LANGUAGE": "cs"}


def _at(weeks: float) -> datetime:
    """A weighing at noon, so many weeks after the hatch."""
    day = HATCHED + timedelta(days=round(weeks * 7))
    return datetime(day.year, day.month, day.day, 9, tzinfo=UTC)


def _series(*pairs: tuple[float, int]) -> list[Weighing]:
    return [Weighing(at=_at(weeks), grams=grams) for weeks, grams in pairs]


def _assess(
    weighings: list[Weighing],
    hatched: date | None = HATCHED,
    precision: HatchPrecision = HatchPrecision.DAY,
    lengths: list[growth.Measurement] | None = None,
) -> growth.Assessment:
    found = growth.assess(DRAGON, hatched, precision, weighings, lengths)
    assert found is not None
    return found


# --- the shipped curve -----------------------------------------------------


def test_the_shipped_file_reads_and_every_band_rises() -> None:
    curves = growth.parse(yaml.safe_load((DATA_DIR / growth.GROWTH_FILE).read_text("utf-8")))

    assert (DRAGON, growth.WEIGHT) in curves
    assert (DRAGON, growth.TOTAL_LENGTH) in curves
    for curve in curves.values():
        # A curve read in fewer than two places would break the catalogue's rule.
        assert len(curve.sources) >= 2
        for before, after in zip(curve.points, curve.points[1:], strict=False):
            assert after.low >= before.low
            assert after.high >= before.high


def test_the_band_is_straight_between_points_and_flat_past_the_last() -> None:
    curve = growth.curve_for(DRAGON, growth.WEIGHT)
    assert curve is not None

    assert curve.band_at(0) == (3, 5)
    assert curve.band_at(2) == pytest.approx((6.5, 15))
    assert curve.band_at(500) == curve.band_at(78)
    slow, fast = curve.weekly_gain_at(2)
    assert (slow, fast) == pytest.approx((1.75, 5))
    assert curve.weekly_gain_at(100) == (0, 0)


def test_a_species_with_no_curve_gets_no_verdict() -> None:
    assert growth.assess("python_regius", HATCHED, HatchPrecision.DAY, _series((10, 40))) is None
    assert growth.assess(None, HATCHED, HatchPrecision.DAY, _series((10, 40))) is None


@pytest.mark.parametrize(
    ("text", "complaint"),
    [
        ("x: 1", "not a list"),
        ("x: [{measure: weight, points: [[0, 1, 2]]}]", "two points"),
        ("x: [{measure: size, points: [[0, 1, 2], [1, 2, 3]]}]", "measure"),
        ("x: [{measure: weight, points: [[0, 3, 2], [1, 4, 5]]}]", "low not above"),
        ("x: [{measure: weight, points: [[2, 1, 2], [1, 2, 3]]}]", "must rise"),
        ("x: [{measure: weight, points: [[0, one, 2], [1, 2, 3]]}]", "not a number"),
    ],
)
def test_a_broken_growth_file_is_refused(text: str, complaint: str) -> None:
    with pytest.raises(growth.GrowthDataError, match=complaint):
        growth.parse(yaml.safe_load(text))


# --- the rules ---------------------------------------------------------------


def test_a_juvenile_in_the_band_and_gaining_is_growing_well() -> None:
    found = _assess(_series((10, 50), (12, 62), (14, 76), (16, 90)))

    assert found.verdict is Verdict.GOOD
    assert found.has(Finding.IN_BAND)
    assert found.has(Finding.GAINING)
    assert found.weekly_gain == pytest.approx(7.0)
    assert found.band is not None
    assert found.band[0] <= 90 <= found.band[1]
    assert found.chart is not None
    assert len(found.chart.points) == 4


def test_a_single_week_without_gain_is_not_a_worry() -> None:
    found = _assess(_series((10, 50), (12, 62), (14, 76), (15, 76)))

    assert not found.has(Finding.STALLED)
    assert found.verdict is Verdict.GOOD


def test_three_weeks_without_gain_is_worth_a_look_five_need_attention() -> None:
    three = _assess(_series((8, 40), (9, 46), (10, 46), (11, 45), (12, 46)))
    five = _assess(_series((8, 40), (9, 46), (11, 46), (13, 46), (14, 46)))

    assert three.has(Finding.STALLED)
    assert three.stalled_days == 21
    assert three.verdict is Verdict.WATCH
    assert five.has(Finding.STALLED)
    assert five.verdict is Verdict.CONCERN


def test_a_juvenile_that_loses_needs_attention_but_a_stool_does_not_count() -> None:
    losing = _assess(_series((12, 80), (13, 86), (14, 78)))
    stool = _assess(_series((12, 80), (13, 86), (13.3, 84)))

    assert losing.has(Finding.LOSING)
    assert losing.verdict is Verdict.CONCERN
    assert losing.loss_g == 8
    assert not stool.has(Finding.LOSING)


def test_slow_and_fast_against_the_slope_of_the_band() -> None:
    slow = _assess(_series((20, 150), (22, 152), (24, 154)))
    fast = _assess(_series((6, 30), (8, 62), (10, 94)))

    assert slow.has(Finding.SLOW)
    assert slow.verdict is Verdict.WATCH
    assert fast.has(Finding.FAST)


def test_far_under_the_band_needs_attention() -> None:
    found = _assess(_series((24, 90), (26, 100)))

    assert found.has(Finding.FAR_BELOW_BAND)
    assert found.verdict is Verdict.CONCERN


def test_without_a_hatch_date_only_gain_and_loss_are_judged() -> None:
    found = _assess(_series((10, 50), (12, 62), (14, 76)), hatched=None)

    assert found.has(Finding.NO_AGE)
    assert found.has(Finding.GAINING)
    assert found.band is None
    assert found.chart is None
    assert found.verdict is Verdict.GOOD


def test_a_hatch_year_alone_does_not_place_a_juvenile_in_a_band() -> None:
    found = _assess(
        _series((10, 50), (12, 62)), hatched=date(2026, 1, 1), precision=HatchPrecision.YEAR
    )

    assert found.has(Finding.AGE_IMPRECISE)
    assert found.band is None
    assert not found.has(Finding.IN_BAND)


def test_a_grown_animal_is_judged_only_for_losing() -> None:
    steady = _assess(_series((120, 420), (124, 410), (128, 415)))
    brumating = _assess(_series((120, 420), (128, 370)))

    assert steady.adult
    assert steady.has(Finding.ADULT_STEADY)
    assert steady.verdict is Verdict.GOOD
    assert brumating.has(Finding.LOSING)
    assert brumating.verdict is Verdict.CONCERN


def test_one_weighing_asks_for_another() -> None:
    found = _assess(_series((10, 50)))

    assert found.has(Finding.FEW_WEIGHINGS)
    assert found.has(Finding.IN_BAND)


def test_length_is_a_look_at_most() -> None:
    short = [growth.Measurement(at=_at(26), mm=220)]

    found = _assess(_series((24, 200), (26, 215)), lengths=short)

    assert found.has(Finding.LENGTH_BELOW)
    assert found.verdict is Verdict.WATCH
    assert found.length_band == (290, 410)


def test_only_total_length_counts() -> None:
    picked = growth.total_lengths(
        {
            LengthMeasure.TOTAL.value: [type("M", (), {"at": _at(5), "mm": 120})()],
            LengthMeasure.SNOUT_VENT.value: [type("M", (), {"at": _at(5), "mm": 60})()],
        }
    )

    assert [item.mm for item in picked] == [120]


def test_a_curve_from_another_file_is_used_when_given(tmp_path: Path) -> None:
    path = tmp_path / "growth.yaml"
    path.write_text(
        "pogona_vitticeps:\n- measure: weight\n  points: [[0, 100, 200], [10, 100, 200]]\n",
        encoding="utf-8",
    )

    found = growth.assess(DRAGON, HATCHED, HatchPrecision.DAY, _series((5, 50)), path=path)

    assert found is not None
    assert found.has(Finding.FAR_BELOW_BAND)


# --- the screens -------------------------------------------------------------


def _dragon(session: object, uid: str, hatched: date) -> Animal:
    species = session.scalar(select(Species).where(Species.code == DRAGON))  # type: ignore[attr-defined]
    assert species is not None
    animal = Animal(
        uid=uid,
        name="Hvězdička",
        species_id=species.id,
        status=AnimalStatus.JUVENILE,
        hatch_date=hatched,
        hatch_precision=HatchPrecision.DAY,
    )
    session.add(animal)  # type: ignore[attr-defined]
    session.flush()  # type: ignore[attr-defined]
    return animal


def test_the_card_and_the_weight_history_show_the_growth(build_client: ClientFactory) -> None:
    now = datetime.now(UTC).replace(hour=9, minute=0, second=0, microsecond=0)
    hatched = (now - timedelta(weeks=16)).date()
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            animal = _dragon(session, "PV-9901", hatched)
            for weeks_back, grams in ((6, 50), (4, 62), (2, 76), (0, 90)):
                record(
                    session,
                    EventType.WEIGHT,
                    animal=animal,
                    payload={"grams": grams},
                    ts=now - timedelta(weeks=weeks_back),
                )
            animal_id = animal.id
        card = client.get(f"/animals/{animal_id}").text
        history = client.get(f"/animals/{animal_id}/history?tab=weight").text

    assert "growth-fact growth-good" in card
    assert "Growing well" in card
    assert 'id="growth"' in history
    assert "g-band" in history
    assert "is within the usual" in history


def test_the_growth_reads_in_czech(build_client: ClientFactory) -> None:
    now = datetime.now(UTC).replace(hour=9, minute=0, second=0, microsecond=0)
    hatched = (now - timedelta(weeks=14)).date()
    with build_client(CZECH) as client:
        with session_scope() as session:
            animal = _dragon(session, "PV-9902", hatched)
            for weeks_back, grams in ((4, 60), (3, 66), (1, 66), (0, 65)):
                record(
                    session,
                    EventType.WEIGHT,
                    animal=animal,
                    payload={"grams": grams},
                    ts=now - timedelta(weeks=weeks_back),
                )
            animal_id = animal.id
        history = client.get(f"/animals/{animal_id}/history?tab=weight").text

    assert "Stojí za pohled" in history
    assert "Bez přírůstku 21 dní" in history


def test_a_snake_has_no_growth_fact(build_client: ClientFactory) -> None:
    with build_client(ENGLISH) as client:
        with session_scope() as session:
            species = session.scalar(select(Species).where(Species.code == "python_regius"))
            assert species is not None
            animal = Animal(uid="PR-9903", species_id=species.id)
            session.add(animal)
            session.flush()
            animal_id = animal.id
        card = client.get(f"/animals/{animal_id}").text

    assert "growth-fact" not in card
