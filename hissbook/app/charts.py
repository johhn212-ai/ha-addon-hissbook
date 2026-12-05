"""Drawing a weight history without asking the browser to fetch a library.

The chart is built on the server as plain SVG, for the same reason the rest of
the panel loads nothing from the internet: it has to work in a house with no
connection, on a phone in a cold garage, in print. Colour lives in the
stylesheet, so one chart serves the light theme and the dark one.

The awkward cases are the ordinary ones here. A keeper who has weighed an
animal once has one point, not a line; one who has just bought it has none.
Neither is an error and neither may be allowed to draw nothing recognisable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Final

from app.events import Weighing

# The drawing area in its own units. The SVG is scaled to whatever width the
# card gives it; these decide the proportions and how thick a line looks.
WIDTH: Final[int] = 720
HEIGHT: Final[int] = 260
PAD_LEFT: Final[int] = 64
PAD_RIGHT: Final[int] = 16
PAD_TOP: Final[int] = 16
PAD_BOTTOM: Final[int] = 34

# A flat history still needs a band to sit in, or every point lands on one
# line at the bottom of the box.
MIN_BAND_G: Final[int] = 20
GRID_LINES: Final[int] = 4


@dataclass(frozen=True)
class Point:
    """One weighing placed on the drawing."""

    x: int
    y: int
    grams: int
    at: datetime

    @property
    def on(self) -> date:
        """The day of the weighing, for the label under a point."""
        return self.at.date()


@dataclass(frozen=True)
class GridLine:
    """One horizontal rule with the weight it stands for."""

    y: int
    grams: int


@dataclass(frozen=True)
class WeightChart:
    """A weight history ready to be drawn, or the reason there is nothing."""

    points: list[Point] = field(default_factory=list)
    grid: list[GridLine] = field(default_factory=list)
    low_g: int = 0
    high_g: int = 0
    first: datetime | None = None
    last: datetime | None = None

    @property
    def view_box(self) -> str:
        """The SVG viewBox of the whole drawing."""
        return f"0 0 {WIDTH} {HEIGHT}"

    @property
    def empty(self) -> bool:
        """Whether there is nothing to draw."""
        return not self.points

    @property
    def single(self) -> bool:
        """Whether there is one weighing, which is a dot and not a line."""
        return len(self.points) == 1

    @property
    def path(self) -> str:
        """The line through the points, empty when there is no line to draw."""
        if len(self.points) < 2:
            return ""
        head, *rest = self.points
        moves = " ".join(f"L {point.x} {point.y}" for point in rest)
        return f"M {head.x} {head.y} {moves}"

    @property
    def area(self) -> str:
        """The same line closed along the bottom, for the wash under it."""
        if len(self.points) < 2:
            return ""
        floor = HEIGHT - PAD_BOTTOM
        first = self.points[0]
        last = self.points[-1]
        return f"{self.path} L {last.x} {floor} L {first.x} {floor} Z"

    @property
    def gain_g(self) -> int:
        """How much the animal has put on since the first weighing."""
        if len(self.points) < 2:
            return 0
        return self.points[-1].grams - self.points[0].grams


def _band(values: list[int]) -> tuple[int, int]:
    """Return the weights the drawing spans, widened when they are equal."""
    low = min(values)
    high = max(values)
    if high - low >= MIN_BAND_G:
        margin = max(1, (high - low) // 10)
        return max(0, low - margin), high + margin
    middle = (low + high) // 2
    half = MIN_BAND_G // 2
    return max(0, middle - half), middle + half


def _round_to(value: int, step: int) -> int:
    """Round a weight to something a person would read off an axis."""
    return round(value / step) * step


def weight_chart(series: list[Weighing]) -> WeightChart:
    """Turn a weight history into a drawing.

    With no weighings the chart is empty and the card says so. With one, the
    point sits in the middle of the box: a line needs two, but a dot is honest
    and shows the figure it stands for.
    """
    if not series:
        return WeightChart()

    ordered = sorted(series, key=lambda item: item.at)
    grams = [item.grams for item in ordered]
    low, high = _band(grams)
    span = max(1, high - low)

    floor = HEIGHT - PAD_BOTTOM
    ceiling = PAD_TOP
    usable_height = floor - ceiling
    left = PAD_LEFT
    right = WIDTH - PAD_RIGHT
    usable_width = right - left

    def y_for(value: int) -> int:
        return int(floor - (value - low) / span * usable_height)

    if len(ordered) == 1:
        points = [
            Point(
                x=left + usable_width // 2,
                y=y_for(ordered[0].grams),
                grams=ordered[0].grams,
                at=ordered[0].at,
            )
        ]
    else:
        first_at = ordered[0].at
        last_at = ordered[-1].at
        seconds = (last_at - first_at).total_seconds()
        points = [
            Point(
                x=left
                + (
                    int((item.at - first_at).total_seconds() / seconds * usable_width)
                    if seconds > 0
                    # Several weighings on one day: spread them evenly rather
                    # than stack them on one pixel.
                    else int(index / (len(ordered) - 1) * usable_width)
                ),
                y=y_for(item.grams),
                grams=item.grams,
                at=item.at,
            )
            for index, item in enumerate(ordered)
        ]

    step = max(1, _round_to(max(1, span // GRID_LINES), 10) or span // GRID_LINES)
    grid: list[GridLine] = []
    value = _round_to(low, step)
    while value <= high:
        if value >= low:
            grid.append(GridLine(y=y_for(value), grams=value))
        value += step

    return WeightChart(
        points=points,
        grid=grid,
        low_g=grams[0],
        high_g=max(grams),
        first=ordered[0].at,
        last=ordered[-1].at,
    )


# The feed mix: what an animal was given, as a ring of shares. Drawn with one
# circle per slice and a dash, which every browser and every printer renders
# the same, rather than with arc paths.
MIX_RADIUS: Final[float] = 15.915494309189533  # a circumference of exactly 100
MIX_PERIODS: Final[tuple[str, ...]] = ("30", "90", "365", "all")
MIX_COLOURS: Final[int] = 6


@dataclass(frozen=True)
class Slice:
    """One food in the ring: how many feeds, what share, and where it sits."""

    key: str
    feeds: int
    share: float
    offset: float
    colour: int


@dataclass(frozen=True)
class MixChart:
    """The ring of what was fed, and how many feeds it is made of."""

    slices: list[Slice] = field(default_factory=list)
    total: int = 0

    @property
    def empty(self) -> bool:
        """Whether there is nothing to draw."""
        return self.total == 0


def feed_mix(
    feeds: list[tuple[str, bool]],
) -> MixChart:
    """Return the ring for a list of (food key, taken) pairs, largest share first.

    The key is the food group, or the free text when no group was recorded;
    the caller has already left out what the chosen mode does not count.
    """
    counted: dict[str, int] = {}
    for key, _taken in feeds:
        counted[key] = counted.get(key, 0) + 1
    total = sum(counted.values())
    if not total:
        return MixChart()
    slices: list[Slice] = []
    offset = 0.0
    for index, (key, number) in enumerate(
        sorted(counted.items(), key=lambda pair: (-pair[1], pair[0]))
    ):
        share = number / total * 100
        slices.append(
            Slice(key=key, feeds=number, share=share, offset=offset, colour=index % MIX_COLOURS)
        )
        offset += share
    return MixChart(slices=slices, total=total)
