"""Health cases: one problem of one animal, followed to its end.

A case is opened with a few words for what is wrong, collects entries as the
days go by - what was seen, what the vet said, what was done, each dose given,
a check - and medication courses with their dose, how often and until when.
It is closed with an outcome. The dose due next is worked out from the course
and the doses written down, never stored, so a dose given late moves the next
one rather than leaving a stale reminder behind.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.digits import is_whole
from app.models import Animal, HealthCase, HealthEntry, Medication

KINDS: Final[tuple[str, ...]] = ("observation", "vet", "treatment", "check", "dose")
# What a keeper writes by hand; a dose is written by the "given" button.
WRITTEN_KINDS: Final[tuple[str, ...]] = ("observation", "vet", "treatment", "check")
MAX_TITLE: Final[int] = 200
MAX_NAME: Final[int] = 128
MAX_DOSE: Final[int] = 64
MAX_TEXT: Final[int] = 2000
MAX_EVERY: Final[int] = 60
MAX_COURSE_DAYS: Final[int] = 365

REASON_TITLE: Final[str] = "title"
REASON_DAY: Final[str] = "day"
REASON_BEFORE: Final[str] = "before"
REASON_KIND: Final[str] = "kind"
REASON_TEXT: Final[str] = "text"
REASON_NAME: Final[str] = "name"
REASON_EVERY: Final[str] = "every"
REASON_DAYS: Final[str] = "days"
REASON_CLOSED: Final[str] = "closed"
REASON_DONE: Final[str] = "done"


class HealthError(Exception):
    """Something about a case that cannot be stored, with the reason."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _day(raw: str | None, today: date, *, future: bool = False) -> date:
    if raw in (None, ""):
        return today
    try:
        day = date.fromisoformat(str(raw))
    except ValueError as error:
        raise HealthError(REASON_DAY) from error
    if day > today and not future:
        raise HealthError(REASON_DAY)
    return day


def _whole(raw: str | None, low: int, high: int, reason: str) -> int | None:
    if raw in (None, ""):
        return None
    if not is_whole(raw) or not low <= int(str(raw)) <= high:
        raise HealthError(reason)
    return int(str(raw))


@dataclass(frozen=True)
class Course:
    """A medication course with what its doses say about it."""

    row: Medication
    given: int
    last_given: date | None

    @property
    def next_due(self) -> date | None:
        """The day the next dose is due, or None for a course that is over."""
        if self.row.stopped_on is not None:
            return None
        due = self.row.first_on + timedelta(days=self.given * self.row.every_days)
        if self.row.last_on is not None and due > self.row.last_on:
            return None
        return due

    @property
    def planned(self) -> int | None:
        """How many doses the course is, when it has an end."""
        if self.row.last_on is None:
            return None
        return (self.row.last_on - self.row.first_on).days // self.row.every_days + 1

    @property
    def over(self) -> bool:
        """Whether no dose is due any more."""
        return self.next_due is None


@dataclass
class CaseView:
    """A case with its entries, newest first, and its courses."""

    case: HealthCase
    entries: list[HealthEntry] = field(default_factory=list)
    courses: list[Course] = field(default_factory=list)

    @property
    def open(self) -> bool:
        """Whether the case is still running."""
        return self.case.closed_on is None


def _course(session: Session, medication: Medication) -> Course:
    given, last = session.execute(
        select(func.count(HealthEntry.id), func.max(HealthEntry.day)).where(
            HealthEntry.medication_id == medication.id, HealthEntry.kind == "dose"
        )
    ).one()
    return Course(row=medication, given=int(given or 0), last_given=last)


def cases_for(session: Session, animal_id: int) -> list[CaseView]:
    """Return the cases of one animal: open ones first, then the newest."""
    views: list[CaseView] = []
    for case in session.scalars(
        select(HealthCase)
        .where(HealthCase.animal_id == animal_id)
        .order_by(
            HealthCase.closed_on.is_not(None), HealthCase.opened_on.desc(), HealthCase.id.desc()
        )
    ):
        entries = list(
            session.scalars(
                select(HealthEntry)
                .where(HealthEntry.case_id == case.id)
                .order_by(HealthEntry.day.desc(), HealthEntry.id.desc())
            )
        )
        courses = [
            _course(session, medication)
            for medication in session.scalars(
                select(Medication).where(Medication.case_id == case.id).order_by(Medication.id)
            )
        ]
        views.append(CaseView(case=case, entries=entries, courses=courses))
    return views


def open_case(
    session: Session,
    animal: Animal,
    *,
    title: str | None,
    opened_on: str | None,
    note: str | None,
    today: date,
) -> HealthCase:
    """Open a case. Nothing is committed here."""
    text = (title or "").strip()
    if not text or len(text) > MAX_TITLE:
        raise HealthError(REASON_TITLE)
    case = HealthCase(
        animal_id=animal.id,
        title=text,
        opened_on=_day(opened_on, today),
        note=(note or "").strip()[:MAX_TEXT] or None,
    )
    session.add(case)
    session.flush()
    return case


def _require_open(case: HealthCase) -> None:
    if case.closed_on is not None:
        raise HealthError(REASON_CLOSED)


def add_entry(
    session: Session,
    case: HealthCase,
    *,
    kind: str | None,
    day: str | None,
    text: str | None,
    today: date,
    user: str | None = None,
) -> HealthEntry:
    """Write one step of a case."""
    _require_open(case)
    if kind not in WRITTEN_KINDS:
        raise HealthError(REASON_KIND)
    words = (text or "").strip()
    if not words or len(words) > MAX_TEXT:
        raise HealthError(REASON_TEXT)
    when = _day(day, today)
    if when < case.opened_on:
        raise HealthError(REASON_BEFORE)
    entry = HealthEntry(case_id=case.id, kind=kind, day=when, text=words, user=user or None)
    session.add(entry)
    session.flush()
    return entry


def add_medication(
    session: Session,
    case: HealthCase,
    *,
    name: str | None,
    dose: str | None,
    every_days: str | None,
    first_on: str | None,
    course_days: str | None,
    today: date,
) -> Medication:
    """Start a course: a medicine, a dose, every so many days, for so many days."""
    _require_open(case)
    named = (name or "").strip()
    if not named or len(named) > MAX_NAME:
        raise HealthError(REASON_NAME)
    every = _whole(every_days, 1, MAX_EVERY, REASON_EVERY) or 1
    length = _whole(course_days, 1, MAX_COURSE_DAYS, REASON_DAYS)
    start = _day(first_on, today, future=True)
    if start < case.opened_on:
        raise HealthError(REASON_BEFORE)
    medication = Medication(
        case_id=case.id,
        name=named,
        dose=(dose or "").strip()[:MAX_DOSE] or None,
        every_days=every,
        first_on=start,
        last_on=start + timedelta(days=length - 1) if length else None,
    )
    session.add(medication)
    session.flush()
    return medication


def give(
    session: Session,
    medication: Medication,
    *,
    day: str | None,
    today: date,
    user: str | None = None,
) -> HealthEntry:
    """Write down a dose given."""
    case = session.get(HealthCase, medication.case_id)
    if case is None:
        raise HealthError(REASON_CLOSED)
    _require_open(case)
    if _course(session, medication).over:
        raise HealthError(REASON_DONE)
    text = medication.name if not medication.dose else f"{medication.name} · {medication.dose}"
    entry = HealthEntry(
        case_id=case.id,
        medication_id=medication.id,
        kind="dose",
        day=_day(day, today),
        text=text,
        user=user or None,
    )
    session.add(entry)
    session.flush()
    return entry


def stop(session: Session, medication: Medication, *, today: date) -> Medication:
    """End a course before its last day, or one that had no last day."""
    medication.stopped_on = max(today, medication.first_on)
    session.flush()
    return medication


def close_case(
    session: Session,
    case: HealthCase,
    *,
    closed_on: str | None,
    outcome: str | None,
    today: date,
) -> HealthCase:
    """Close a case with its outcome; courses still running stop with it."""
    _require_open(case)
    day = _day(closed_on, today)
    if day < case.opened_on:
        raise HealthError(REASON_BEFORE)
    case.closed_on = day
    case.outcome = (outcome or "").strip()[:MAX_TITLE] or None
    for medication in session.scalars(
        select(Medication).where(Medication.case_id == case.id, Medication.stopped_on.is_(None))
    ):
        if medication.last_on is None or medication.last_on > day:
            medication.stopped_on = max(day, medication.first_on)
    session.flush()
    return case


def open_count(session: Session, animal_id: int) -> int:
    """How many cases of an animal are still open."""
    return int(
        session.scalar(
            select(func.count(HealthCase.id)).where(
                HealthCase.animal_id == animal_id, HealthCase.closed_on.is_(None)
            )
        )
        or 0
    )


@dataclass(frozen=True)
class DoseDue:
    """A dose due, for the reminders."""

    animal: Animal
    case: HealthCase
    course: Course
    due_on: date


def doses_due(session: Session, today: date) -> list[DoseDue]:
    """Return every dose due today or before, in open cases of animals still kept."""
    found: list[DoseDue] = []
    for medication, case, animal in session.execute(
        select(Medication, HealthCase, Animal)
        .join(HealthCase, HealthCase.id == Medication.case_id)
        .join(Animal, Animal.id == HealthCase.animal_id)
        .where(
            HealthCase.closed_on.is_(None),
            Medication.stopped_on.is_(None),
            Animal.deleted_at.is_(None),
        )
        .order_by(Medication.first_on, Medication.id)
    ):
        course = _course(session, medication)
        due = course.next_due
        if due is not None and due <= today:
            found.append(DoseDue(animal=animal, case=case, course=course, due_on=due))
    return found


__all__ = [
    "KINDS",
    "WRITTEN_KINDS",
    "CaseView",
    "Course",
    "DoseDue",
    "HealthError",
    "add_entry",
    "add_medication",
    "cases_for",
    "close_case",
    "doses_due",
    "give",
    "open_case",
    "open_count",
    "stop",
]
