"""Whether a young animal is growing as its species usually does.

The catalogue gives, for a species, a band of the usual weight and total length
by age in weeks (catalogue/data/growth_references.yaml). This module puts an
animal's own weighings against that band and against itself:

- where the latest weight sits in the band for its age,
- how fast it has been gaining over the last weeks, against the gain the band
  expects at that age (the slope of its edges),
- whether it has stopped gaining, or lost.

The last two need no age at all, so an animal bought without a hatch date is
still watched for the thing that matters most: a juvenile that stands still
or loses weight for weeks.

A single week is never judged. A juvenile with a full belly weighs several
grams more than the same one after a stool, and young animals grow in spurts
around a shed, so a week without gain is ordinary. The keepers' rule this
follows is the one in every care sheet: worry when the weight stands or falls
for two to three weeks in a row, not before.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import IntEnum, StrEnum
from pathlib import Path
from typing import Any, Final

import yaml

from app.catalogue_source import DATA_DIR
from app.enums import HatchPrecision, LengthMeasure
from app.events import Weighing

GROWTH_FILE: Final[str] = "growth_references.yaml"
WEIGHT: Final[str] = "weight"
TOTAL_LENGTH: Final[str] = "total_length"

# The trend is the least-squares slope over this many days back from the
# latest weighing; with fewer than two weighings in it, the last two are used
# if they are no further apart than the longest gap.
TREND_WINDOW: Final[timedelta] = timedelta(days=28)
TREND_MIN_SPAN: Final[timedelta] = timedelta(days=10)
TREND_LONGEST_GAP: Final[timedelta] = timedelta(days=42)
# How far back a loss or a standstill is looked for.
LOOKBACK: Final[timedelta] = timedelta(days=90)
# A standstill worth a look, and one worth acting on.
STALL_WATCH_DAYS: Final[int] = 21
STALL_CONCERN_DAYS: Final[int] = 35
# A juvenile should not lose at all, but a stool weighs something: below this
# it is the scale, not the animal.
JUVENILE_LOSS_MIN_G: Final[int] = 3
JUVENILE_LOSS_PCT: Final[float] = 5.0
ADULT_LOSS_WATCH_PCT: Final[float] = 5.0
ADULT_LOSS_CONCERN_PCT: Final[float] = 10.0
# How far under the band a weight has to be before it is more than a look.
FAR_BELOW: Final[float] = 0.8
# A trend under half the slower edge of the band is slow, over one and a half
# times the faster edge is fast.
SLOW_FACTOR: Final[float] = 0.5
FAST_FACTOR: Final[float] = 1.5
# A hatch date known to the year is up to six months out, which for a juvenile
# is the whole difference between two bands.
IMPRECISE: Final[frozenset[HatchPrecision]] = frozenset(
    {HatchPrecision.YEAR, HatchPrecision.UNKNOWN}
)


class Verdict(IntEnum):
    """How the growth looks, worst last so the worst finding wins."""

    UNKNOWN = 0
    GOOD = 1
    WATCH = 2
    CONCERN = 3

    @property
    def key(self) -> str:
        """The name the templates and the stylesheet use."""
        return self.name.lower()


class Finding(StrEnum):
    """One thing the comparison found."""

    IN_BAND = "in_band"
    BELOW_BAND = "below_band"
    FAR_BELOW_BAND = "far_below_band"
    ABOVE_BAND = "above_band"
    GAINING = "gaining"
    SLOW = "slow"
    FAST = "fast"
    STALLED = "stalled"
    LOSING = "losing"
    ADULT_STEADY = "adult_steady"
    LENGTH_BELOW = "length_below"
    LENGTH_ABOVE = "length_above"
    NO_AGE = "no_age"
    AGE_IMPRECISE = "age_imprecise"
    FEW_WEIGHINGS = "few_weighings"


SEVERITY: Final[dict[Finding, Verdict]] = {
    Finding.IN_BAND: Verdict.GOOD,
    Finding.GAINING: Verdict.GOOD,
    Finding.ADULT_STEADY: Verdict.GOOD,
    Finding.BELOW_BAND: Verdict.WATCH,
    Finding.ABOVE_BAND: Verdict.WATCH,
    Finding.SLOW: Verdict.WATCH,
    Finding.FAST: Verdict.WATCH,
    Finding.LENGTH_BELOW: Verdict.WATCH,
    Finding.LENGTH_ABOVE: Verdict.WATCH,
    Finding.FAR_BELOW_BAND: Verdict.CONCERN,
    Finding.NO_AGE: Verdict.UNKNOWN,
    Finding.AGE_IMPRECISE: Verdict.UNKNOWN,
    Finding.FEW_WEIGHINGS: Verdict.UNKNOWN,
    # Stalled and losing are graded where they are found.
}


@dataclass(frozen=True)
class BandPoint:
    """The usual range at one age."""

    weeks: float
    low: float
    high: float


@dataclass(frozen=True)
class Source:
    """Where a curve was read."""

    title: str
    url: str


@dataclass(frozen=True)
class Curve:
    """The usual growth of one species in one measure."""

    species: str
    measure: str
    adult_from_weeks: float
    points: tuple[BandPoint, ...]
    sources: tuple[Source, ...] = ()

    def band_at(self, weeks: float) -> tuple[float, float]:
        """Return the low and high edge at an age, straight between the points."""
        first, last = self.points[0], self.points[-1]
        if weeks <= first.weeks:
            return first.low, first.high
        if weeks >= last.weeks:
            return last.low, last.high
        for before, after in zip(self.points, self.points[1:], strict=False):
            if before.weeks <= weeks <= after.weeks:
                share = (weeks - before.weeks) / (after.weeks - before.weeks)
                return (
                    before.low + (after.low - before.low) * share,
                    before.high + (after.high - before.high) * share,
                )
        return last.low, last.high

    def weekly_gain_at(self, weeks: float) -> tuple[float, float]:
        """Return the weekly gain the band expects at an age, slower edge first.

        It is the slope of the two edges over the stretch the age falls in. The
        two edges can cross over in steepness (a band that narrows), so the
        pair is sorted rather than taken as low edge and high edge.
        """
        if weeks >= self.points[-1].weeks:
            return 0.0, 0.0
        before, after = self.points[0], self.points[1]
        for left, right in zip(self.points, self.points[1:], strict=False):
            if left.weeks <= weeks < right.weeks:
                before, after = left, right
                break
        span = after.weeks - before.weeks
        slopes = sorted(((after.low - before.low) / span, (after.high - before.high) / span))
        return max(0.0, slopes[0]), max(0.0, slopes[1])


class GrowthDataError(ValueError):
    """The growth file does not say what it should."""


def _number(value: Any, where: str) -> float:  # noqa: ANN401
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        message = f"{where}: {value!r} is not a number"
        raise GrowthDataError(message)
    return float(value)


def parse(data: Any) -> dict[tuple[str, str], Curve]:  # noqa: ANN401
    """Read the growth file into curves by (species code, measure), refusing nonsense.

    The keys themselves are checked with the rest of the catalogue; this checks
    what only this module reads: that the points rise in age, that a low edge
    is not above its high edge and that nothing is negative.
    """
    curves: dict[tuple[str, str], Curve] = {}
    if data is None:
        return curves
    if not isinstance(data, dict):
        message = "the growth file is not a mapping of species"
        raise GrowthDataError(message)
    for species, rows in data.items():
        if not isinstance(rows, list):
            message = f"{species}: is not a list of curves"
            raise GrowthDataError(message)
        for index, row in enumerate(rows):
            where = f"{species}[{index}]"
            if not isinstance(row, dict):
                message = f"{where}: is not a mapping"
                raise GrowthDataError(message)
            measure = str(row.get("measure", ""))
            if measure not in (WEIGHT, TOTAL_LENGTH):
                message = f"{where}: measure {measure!r} is not weight or total_length"
                raise GrowthDataError(message)
            raw_points = row.get("points")
            if not isinstance(raw_points, list) or len(raw_points) < 2:
                message = f"{where}: needs at least two points"
                raise GrowthDataError(message)
            points: list[BandPoint] = []
            for number, raw in enumerate(raw_points):
                spot = f"{where}.points[{number}]"
                if not isinstance(raw, list) or len(raw) != 3:
                    message = f"{spot}: is not [weeks, low, high]"
                    raise GrowthDataError(message)
                weeks, low, high = (_number(value, spot) for value in raw)
                if weeks < 0 or low < 0 or low > high:
                    message = f"{spot}: weeks and low must not be negative, low not above high"
                    raise GrowthDataError(message)
                if points and weeks <= points[-1].weeks:
                    message = f"{spot}: ages must rise"
                    raise GrowthDataError(message)
                points.append(BandPoint(weeks=weeks, low=low, high=high))
            adult = _number(row.get("adult_from_weeks", points[-1].weeks), f"{where}.adult")
            sources = tuple(
                Source(title=str(item.get("title", "")), url=str(item.get("url", "")))
                for item in row.get("sources") or []
                if isinstance(item, dict)
            )
            curves[(str(species), measure)] = Curve(
                species=str(species),
                measure=measure,
                adult_from_weeks=adult,
                points=tuple(points),
                sources=sources,
            )
    return curves


@functools.cache
def _shipped(path: Path) -> dict[tuple[str, str], Curve]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    return parse(data)


def curve_for(species_code: str | None, measure: str, path: Path | None = None) -> Curve | None:
    """Return the curve of a species, or None when the catalogue has none for it."""
    if not species_code:
        return None
    return _shipped(path or DATA_DIR / GROWTH_FILE).get((species_code, measure))


@dataclass(frozen=True)
class Measurement:
    """A length that counts against the band: total length only."""

    at: datetime
    mm: int


@dataclass(frozen=True)
class ChartPoint:
    """One weighing placed on the growth drawing."""

    x: int
    y: int
    grams: int
    weeks: float
    at: datetime


@dataclass(frozen=True)
class ChartTick:
    """One label on an axis."""

    position: int
    value: int


# The drawing has the proportions of the weight chart beside it.
WIDTH: Final[int] = 720
HEIGHT: Final[int] = 260
PAD_LEFT: Final[int] = 64
PAD_RIGHT: Final[int] = 16
PAD_TOP: Final[int] = 16
PAD_BOTTOM: Final[int] = 34
TAIL_WEEKS: Final[float] = 6.0
MIN_WEEKS: Final[float] = 8.0


@dataclass(frozen=True)
class GrowthChart:
    """The band for the ages the animal has been weighed at, with its weighings on it."""

    band: str
    median: str
    points: tuple[ChartPoint, ...]
    y_ticks: tuple[ChartTick, ...]
    x_ticks: tuple[ChartTick, ...]

    @property
    def view_box(self) -> str:
        """The SVG viewBox of the whole drawing."""
        return f"0 0 {WIDTH} {HEIGHT}"

    @property
    def path(self) -> str:
        """The animal's own line, empty with a single weighing."""
        if len(self.points) < 2:
            return ""
        head, *rest = self.points
        return f"M {head.x} {head.y} " + " ".join(f"L {p.x} {p.y}" for p in rest)


def _nice_step(span: float, lines: int) -> int:
    raw = max(1.0, span / lines)
    power = 10 ** math.floor(math.log10(raw))
    for factor in (1, 2, 5, 10):
        if raw <= factor * power:
            return int(factor * power)
    return int(10 * power)


def _chart(curve: Curve, aged: list[tuple[float, Weighing]]) -> GrowthChart:
    start = max(0.0, min(weeks for weeks, _ in aged) - TAIL_WEEKS)
    end = max(weeks for weeks, _ in aged) + TAIL_WEEKS
    if end - start < MIN_WEEKS:
        end = start + MIN_WEEKS
    samples = 48
    ages = [start + (end - start) * i / samples for i in range(samples + 1)]
    edges = [curve.band_at(age) for age in ages]
    top = max(max(high for _, high in edges), max(item.grams for _, item in aged))
    bottom = min(min(low for low, _ in edges), min(item.grams for _, item in aged))
    margin = max(1.0, (top - bottom) * 0.06)
    top += margin
    bottom = max(0.0, bottom - margin)
    floor = HEIGHT - PAD_BOTTOM
    usable_height = floor - PAD_TOP
    usable_width = WIDTH - PAD_RIGHT - PAD_LEFT

    def x_for(weeks: float) -> int:
        return round(PAD_LEFT + (weeks - start) / (end - start) * usable_width)

    def y_for(value: float) -> int:
        return round(floor - (value - bottom) / max(1.0, top - bottom) * usable_height)

    upper = [f"{x_for(age)} {y_for(high)}" for age, (_, high) in zip(ages, edges, strict=True)]
    lower = [
        f"{x_for(age)} {y_for(low)}"
        for age, (low, _) in reversed(list(zip(ages, edges, strict=True)))
    ]
    band = "M " + " L ".join(upper + lower) + " Z"
    middle = [
        f"{x_for(age)} {y_for((low + high) / 2)}"
        for age, (low, high) in zip(ages, edges, strict=True)
    ]
    median = "M " + " L ".join(middle)

    points = tuple(
        ChartPoint(x=x_for(weeks), y=y_for(item.grams), grams=item.grams, weeks=weeks, at=item.at)
        for weeks, item in aged
    )
    step = _nice_step(top - bottom, 4)
    y_ticks: list[ChartTick] = []
    value = math.ceil(bottom / step) * step
    while value <= top:
        y_ticks.append(ChartTick(position=y_for(value), value=int(value)))
        value += step
    week_step = _nice_step(end - start, 6)
    x_ticks: list[ChartTick] = []
    week = math.ceil(start / week_step) * week_step
    while week <= end:
        x_ticks.append(ChartTick(position=x_for(week), value=int(week)))
        week += week_step
    return GrowthChart(
        band=band, median=median, points=points, y_ticks=tuple(y_ticks), x_ticks=tuple(x_ticks)
    )


@dataclass
class Assessment:
    """What the comparison found for one animal."""

    verdict: Verdict = Verdict.UNKNOWN
    findings: list[Finding] = field(default_factory=list)
    age_weeks: float | None = None
    adult: bool = False
    grams: int | None = None
    weighed_at: datetime | None = None
    band: tuple[int, int] | None = None
    weekly_gain: float | None = None
    expected_gain: tuple[float, float] | None = None
    stalled_days: int = 0
    loss_g: int = 0
    loss_pct: float = 0.0
    length_mm: int | None = None
    length_band: tuple[int, int] | None = None
    chart: GrowthChart | None = None
    sources: tuple[Source, ...] = ()

    def add(self, finding: Finding, verdict: Verdict | None = None) -> None:
        """Record a finding and let it raise the verdict."""
        self.findings.append(finding)
        weight = verdict if verdict is not None else SEVERITY[finding]
        self.verdict = max(self.verdict, weight)

    def has(self, finding: Finding) -> bool:
        """Whether a finding was made."""
        return finding in self.findings

    @property
    def age_months(self) -> float | None:
        """The age in months, for the sentence on the card."""
        return None if self.age_weeks is None else self.age_weeks * 7 / 30.4375


def _weeks_between(hatched: date, at: datetime | date) -> float:
    day = at.date() if isinstance(at, datetime) else at
    return (day - hatched).days / 7


def _slope_per_week(series: list[Weighing]) -> float | None:
    """Least-squares gain per week, or None when the weighings span no time."""
    origin = series[0].at
    xs = [(item.at - origin).total_seconds() / 86400 for item in series]
    ys = [float(item.grams) for item in series]
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    spread = sum((x - mean_x) ** 2 for x in xs)
    if spread <= 0:
        return None
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True)) / spread
    return slope * 7


def _trend(series: list[Weighing]) -> float | None:
    latest = series[-1]
    window = [item for item in series if latest.at - item.at <= TREND_WINDOW]
    if len(window) >= 2 and window[-1].at - window[0].at >= TREND_MIN_SPAN:
        return _slope_per_week(window)
    before = series[-2] if len(series) >= 2 else None
    if before is not None and timedelta(days=1) <= latest.at - before.at <= TREND_LONGEST_GAP:
        return _slope_per_week([before, latest])
    return None


def _stalled_days(series: list[Weighing]) -> int:
    """Days since the weight first reached a figure it has not gone past since.

    0 when the latest weighing is the heaviest of the lookback.
    """
    latest = series[-1]
    recent = [item for item in series if latest.at - item.at <= LOOKBACK]
    if all(item.grams < latest.grams for item in recent[:-1]):
        return 0
    first_peak = next(item for item in recent if item.grams >= latest.grams)
    return max(0, (latest.at - first_peak.at).days)


def _loss(series: list[Weighing]) -> tuple[int, float]:
    latest = series[-1]
    recent = [item for item in series if latest.at - item.at <= LOOKBACK]
    heaviest = max(item.grams for item in recent)
    drop = heaviest - latest.grams
    if drop <= 0 or heaviest <= 0:
        return 0, 0.0
    return drop, drop / heaviest * 100


def assess(
    species_code: str | None,
    hatch_date: date | None,
    hatch_precision: HatchPrecision | None,
    weighings: list[Weighing],
    lengths: list[Measurement] | None = None,
    *,
    path: Path | None = None,
) -> Assessment | None:
    """Judge an animal's growth, or return None when its species has no curve.

    Without a curve there is nothing to compare with, and the card stays as it
    was rather than inventing a band.
    """
    curve = curve_for(species_code, WEIGHT, path)
    if curve is None:
        return None
    found = Assessment(sources=curve.sources)
    series = sorted(weighings, key=lambda item: item.at)
    if not series:
        found.add(Finding.FEW_WEIGHINGS)
        return found

    latest = series[-1]
    found.grams = latest.grams
    found.weighed_at = latest.at

    known_age = (
        hatch_date is not None and hatch_precision is not None and hatch_precision not in IMPRECISE
    )
    if hatch_date is None:
        found.add(Finding.NO_AGE)
    elif not known_age:
        found.add(Finding.AGE_IMPRECISE)

    if hatch_date is not None:
        found.age_weeks = max(0.0, _weeks_between(hatch_date, latest.at))
        # A year is enough to say an animal is grown, not to say which week it is in.
        found.adult = found.age_weeks >= curve.adult_from_weeks + (0 if known_age else 26)

    # Position in the band: only with an age that can be trusted, or a grown one.
    if found.age_weeks is not None and (known_age or found.adult):
        low, high = curve.band_at(found.age_weeks)
        found.band = (round(low), round(high))
        if latest.grams < low * FAR_BELOW:
            found.add(Finding.FAR_BELOW_BAND)
        elif latest.grams < low:
            found.add(Finding.BELOW_BAND)
        elif latest.grams > high:
            found.add(Finding.ABOVE_BAND)
        else:
            found.add(Finding.IN_BAND)

    if len(series) < 2:
        found.add(Finding.FEW_WEIGHINGS)
    else:
        found.weekly_gain = _trend(series)
        found.loss_g, found.loss_pct = _loss(series)
        found.stalled_days = _stalled_days(series)
        if found.adult:
            if found.loss_pct >= ADULT_LOSS_CONCERN_PCT:
                found.add(Finding.LOSING, Verdict.CONCERN)
            elif found.loss_pct >= ADULT_LOSS_WATCH_PCT:
                found.add(Finding.LOSING, Verdict.WATCH)
            else:
                found.add(Finding.ADULT_STEADY)
        else:
            losing = found.loss_g >= JUVENILE_LOSS_MIN_G and found.loss_pct >= JUVENILE_LOSS_PCT
            if losing:
                found.add(Finding.LOSING, Verdict.CONCERN)
            elif found.stalled_days >= STALL_CONCERN_DAYS:
                found.add(Finding.STALLED, Verdict.CONCERN)
            elif found.stalled_days >= STALL_WATCH_DAYS:
                found.add(Finding.STALLED, Verdict.WATCH)
            elif found.weekly_gain is not None:
                if found.age_weeks is not None and known_age:
                    found.expected_gain = curve.weekly_gain_at(found.age_weeks)
                    slow, fast = found.expected_gain
                    if found.weekly_gain < slow * SLOW_FACTOR:
                        found.add(Finding.SLOW)
                    elif fast > 0 and found.weekly_gain > fast * FAST_FACTOR:
                        found.add(Finding.FAST)
                    else:
                        found.add(Finding.GAINING)
                elif found.weekly_gain > 0:
                    found.add(Finding.GAINING)

    length_curve = curve_for(species_code, TOTAL_LENGTH, path)
    if lengths and length_curve is not None and hatch_date is not None and known_age:
        measured = max(lengths, key=lambda item: item.at)
        found.length_mm = measured.mm
        low, high = length_curve.band_at(max(0.0, _weeks_between(hatch_date, measured.at)))
        found.length_band = (round(low), round(high))
        # Length is measured rarely and a tail tip can be missing: a look, never more.
        if measured.mm < low:
            found.add(Finding.LENGTH_BELOW)
        elif measured.mm > high:
            found.add(Finding.LENGTH_ABOVE)

    if hatch_date is not None and known_age:
        aged = [(max(0.0, _weeks_between(hatch_date, item.at)), item) for item in series]
        found.chart = _chart(curve, aged)
    return found


def total_lengths(series: dict[str, list[Any]]) -> list[Measurement]:
    """Pick the total lengths out of an animal's length history.

    Snout to vent is a different measure with no band of its own here; mixing
    it in would make every lizard look stunted.
    """
    return [
        Measurement(at=item.at, mm=int(item.mm))
        for item in series.get(LengthMeasure.TOTAL.value, [])
    ]
