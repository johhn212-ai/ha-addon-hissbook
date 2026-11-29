"""The weight chart, and the three histories that break a naive one.

No weighings at all, exactly one, and a run of identical figures: a keeper who
has just bought an animal, one who has weighed it once, and one whose adult
female has sat at the same weight all winter. None of them is an error and
none may draw nothing.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.charts import HEIGHT, PAD_BOTTOM, PAD_TOP, WIDTH, weight_chart
from app.events import Weighing

BASE = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)


def _series(*pairs: tuple[int, int]) -> list[Weighing]:
    return [Weighing(at=BASE + timedelta(days=day), grams=grams) for day, grams in pairs]


def test_no_weighing_draws_nothing_and_says_so() -> None:
    chart = weight_chart([])

    assert chart.empty
    assert chart.points == []
    assert chart.path == ""
    assert chart.view_box == f"0 0 {WIDTH} {HEIGHT}"


def test_one_weighing_is_a_point_and_not_a_line() -> None:
    chart = weight_chart(_series((0, 1200)))

    assert not chart.empty
    assert chart.single
    assert len(chart.points) == 1
    assert chart.path == ""
    assert chart.area == ""
    assert chart.points[0].grams == 1200
    assert chart.gain_g == 0


def test_a_flat_history_does_not_sit_on_the_floor() -> None:
    chart = weight_chart(_series((0, 1200), (30, 1200), (60, 1200)))

    floor = HEIGHT - PAD_BOTTOM
    assert all(PAD_TOP < point.y < floor for point in chart.points)
    assert len({point.y for point in chart.points}) == 1
    assert chart.grid


def test_every_point_stays_inside_the_drawing() -> None:
    chart = weight_chart(_series((0, 90), (10, 400), (40, 1250), (200, 3100)))

    for point in chart.points:
        assert 0 <= point.x <= WIDTH
        assert PAD_TOP <= point.y <= HEIGHT - PAD_BOTTOM
    for line in chart.grid:
        assert PAD_TOP - 1 <= line.y <= HEIGHT - PAD_BOTTOM + 1


def test_the_points_follow_the_days_between_the_weighings() -> None:
    chart = weight_chart(_series((0, 900), (10, 950), (100, 1400)))

    first, middle, last = chart.points
    assert first.x < middle.x < last.x
    # Ten days out of a hundred: the middle point sits near the left.
    assert middle.x - first.x < (last.x - first.x) / 4


def test_several_weighings_on_one_day_are_spread_out() -> None:
    chart = weight_chart([Weighing(BASE, 900), Weighing(BASE, 905), Weighing(BASE, 910)])

    assert len({point.x for point in chart.points}) == 3


def test_a_history_out_of_order_is_drawn_in_order() -> None:
    chart = weight_chart(_series((60, 1400), (0, 900), (30, 1150)))

    assert [point.grams for point in chart.points] == [900, 1150, 1400]
    assert chart.gain_g == 500


def test_the_line_and_its_wash_start_where_the_first_point_is() -> None:
    chart = weight_chart(_series((0, 900), (30, 1150)))

    first = chart.points[0]
    assert chart.path.startswith(f"M {first.x} {first.y}")
    assert chart.area.startswith(chart.path)
    assert chart.area.endswith("Z")


def test_the_feed_mix_is_shares_of_feeds_largest_first() -> None:
    from app.charts import feed_mix

    mix = feed_mix([("rodent", True), ("rodent", True), ("rodent", False), ("insect_hard", True)])

    assert mix.total == 4
    assert [(part.key, part.feeds) for part in mix.slices] == [("rodent", 3), ("insect_hard", 1)]
    assert mix.slices[0].share == 75
    assert mix.slices[1].offset == 75
    assert feed_mix([]).empty
