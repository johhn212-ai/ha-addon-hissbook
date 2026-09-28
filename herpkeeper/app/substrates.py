"""What the floor of a box is covered with, and what each species makes of it.

A keeper fills a box with what the shop had, and nothing in the add-on said
that the pine shavings are on every care sheet's list of things to avoid. This
is the catalogue that says it, and the judgement that puts it on the place.

*A verdict belongs to the pair, with the substrate's own as the fallback.* Most
substrates are good for some species and wrong for others - sand for a desert
lizard and for a tree frog - so the verdict is written per species. Cedar and
pine are harmful to all of them, and they carry a verdict of their own that
holds wherever no species has said otherwise.

*Not known is not unsuitable.* A substrate with neither kind of verdict for a
species is left off its card and shown as unrated on a place, rather than
guessed at in either direction.

*A place is judged, not refused.* A part of the `substrate` kind can name the
substrate it is, and a place whose substrate some occupant's species should
never be kept on says so on its card. The keeper who has just put the tub
together is the one who changes it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.diet import ERROR_NOTE_TOO_LONG, ERROR_NOTE_WITHOUT_ROLE, MAX_NOTE
from app.enums import MaintenanceKind, RecordSource, SubstrateRating
from app.i18n import N_, collation_key, gettext, local_text
from app.models import Animal, MaintenanceItem, Species, SpeciesSubstrate, Substrate
from app.seeding import (
    DISMISSED_SPECIES_SUBSTRATE,
    DISMISSED_SUBSTRATE,
    dismiss,
    substrate_key,
)
from app.species_forms import (
    CODE_PATTERN,
    ERROR_CODE_SHAPE,
    ERROR_NAME_NEEDED,
    ERROR_NOT_A_CHOICE,
    ERROR_REQUIRED,
    MAX_NAME_LENGTH,
)

RATINGS: Final[tuple[SubstrateRating, ...]] = tuple(SubstrateRating)
ERROR_NOT_A_RATING: Final[str] = N_("Choose one of the offered ratings.")


def by_name(rows: list[Substrate]) -> list[Substrate]:
    """Return substrates in the order the reader's language sorts their names."""
    return sorted(rows, key=lambda row: collation_key(local_text(row.name_i18n)))


def every(session: Session) -> list[Substrate]:
    """Return the whole catalogue, by name."""
    return by_name(list(session.scalars(select(Substrate))))


def by_id(session: Session) -> dict[int, Substrate]:
    """Return the whole catalogue keyed by id, for a screen listing parts."""
    return {row.id: row for row in session.scalars(select(Substrate))}


@dataclass(frozen=True)
class Verdict:
    """What one species makes of one substrate, and where the verdict comes from."""

    substrate: Substrate
    rating: SubstrateRating | None
    note_i18n: dict[str, str] | None
    # True when the verdict is the substrate's own rather than one written for
    # this species: cedar's, which holds for everything.
    general: bool


def _lines(session: Session, species_id: int) -> dict[int, SpeciesSubstrate]:
    return {
        line.substrate_id: line
        for line in session.scalars(
            select(SpeciesSubstrate).where(SpeciesSubstrate.species_id == species_id)
        )
    }


def _verdict(substrate: Substrate, line: SpeciesSubstrate | None) -> Verdict:
    if line is not None:
        return Verdict(substrate, line.rating, line.note_i18n, general=False)
    return Verdict(substrate, substrate.default_rating, substrate.note_i18n, general=True)


def verdicts(session: Session, species: Species) -> list[Verdict]:
    """Return every substrate the species has a verdict on, best first."""
    lines = _lines(session, species.id)
    found = [_verdict(substrate, lines.get(substrate.id)) for substrate in every(session)]
    known = [verdict for verdict in found if verdict.rating is not None]
    return sorted(known, key=lambda verdict: RATINGS.index(verdict.rating))  # type: ignore[arg-type]


def verdict_on(session: Session, species_id: int, substrate: Substrate) -> Verdict:
    """Return what one species makes of one substrate."""
    line = session.scalar(
        select(SpeciesSubstrate).where(
            SpeciesSubstrate.species_id == species_id,
            SpeciesSubstrate.substrate_id == substrate.id,
        )
    )
    return _verdict(substrate, line)


def occupants(session: Session, enclosure_id: int) -> list[Species]:
    """Return the species of the animals living in one place, each once."""
    ids = {
        animal.species_id
        for animal in session.scalars(
            select(Animal).where(Animal.enclosure_id == enclosure_id, Animal.deleted_at.is_(None))
        )
    }
    return list(session.scalars(select(Species).where(Species.id.in_(ids)).order_by(Species.id)))


@dataclass(frozen=True)
class Clash:
    """A substrate in a place that one of its occupants should never be kept on."""

    species: Species
    substrate: Substrate
    note_i18n: dict[str, str] | None


def clashes(session: Session, enclosure_id: int) -> dict[int, list[Clash]]:
    """Return, by part, the occupants each substrate in the place is wrong for."""
    kept = occupants(session, enclosure_id)
    found: dict[int, list[Clash]] = {}
    if not kept:
        return found
    for item in session.scalars(
        select(MaintenanceItem).where(
            MaintenanceItem.enclosure_id == enclosure_id,
            MaintenanceItem.kind == MaintenanceKind.SUBSTRATE,
            MaintenanceItem.substrate_id.is_not(None),
        )
    ):
        substrate = session.get(Substrate, item.substrate_id)
        if substrate is None:
            continue
        for species in kept:
            verdict = verdict_on(session, species.id, substrate)
            if verdict.rating is SubstrateRating.NEVER:
                found.setdefault(item.id, []).append(
                    Clash(species=species, substrate=substrate, note_i18n=verdict.note_i18n)
                )
    return found


@dataclass(frozen=True)
class Choice:
    """A substrate as the part form offers it for one place."""

    substrate: Substrate
    # The worst verdict any occupant's species has on it, or None when no
    # occupant has one - which includes a place nobody lives in.
    worst: SubstrateRating | None


def choices_for(session: Session, enclosure_id: int) -> list[Choice]:
    """Return the catalogue as the part form of one place offers it."""
    kept = occupants(session, enclosure_id)
    lines = {species.id: _lines(session, species.id) for species in kept}
    found: list[Choice] = []
    for substrate in every(session):
        ratings = [
            _verdict(substrate, lines[species.id].get(substrate.id)).rating for species in kept
        ]
        known = [rating for rating in ratings if rating is not None]
        worst = max(known, key=RATINGS.index) if known else None
        found.append(Choice(substrate=substrate, worst=worst))
    # Best first, the unrated after the usable and the wrong ones last, so the
    # top of the list is what the occupants should be on. The sort is stable,
    # which keeps each group in the order of its names.
    found.sort(key=_choice_rank)
    return found


def _choice_rank(choice: Choice) -> int:
    """Rank a choice for the part form: recommended, usable, unrated, never."""
    if choice.worst is None:
        return RATINGS.index(SubstrateRating.USABLE) + 1
    if choice.worst is SubstrateRating.NEVER:
        return len(RATINGS) + 1
    return RATINGS.index(choice.worst)


@dataclass(frozen=True)
class Entry:
    """One substrate in the catalogue listing, with what points at it."""

    substrate: Substrate
    used: int
    rated: int

    @property
    def removable(self) -> bool:
        """Whether taking it away would leave a part pointing at nothing."""
        return self.used == 0


def entry_of(session: Session, substrate: Substrate) -> Entry:
    """Return one substrate with its counts."""
    used = session.scalar(
        select(func.count())
        .select_from(MaintenanceItem)
        .where(MaintenanceItem.substrate_id == substrate.id)
    )
    rated = session.scalar(
        select(func.count())
        .select_from(SpeciesSubstrate)
        .where(SpeciesSubstrate.substrate_id == substrate.id)
    )
    return Entry(substrate=substrate, used=used or 0, rated=rated or 0)


def listing(session: Session) -> list[Entry]:
    """Return every substrate with its counts, by name."""
    return [entry_of(session, substrate) for substrate in every(session)]


def delete(session: Session, substrate: Substrate) -> bool:
    """Take a substrate away, but only while no part in a place is made of it.

    Every species' verdict on it goes with it. A shipped one is remembered as
    taken away, or the next start would put it back.
    """
    if not entry_of(session, substrate).removable:
        return False
    for line in session.scalars(
        select(SpeciesSubstrate).where(SpeciesSubstrate.substrate_id == substrate.id)
    ):
        session.delete(line)
    if substrate.source is RecordSource.BUILTIN:
        dismiss(session, DISMISSED_SUBSTRATE, substrate.code)
    session.flush()
    session.delete(substrate)
    session.flush()
    return True


def _rating_of(raw: str) -> SubstrateRating | None:
    return next((rating for rating in RATINGS if rating.value == raw), None)


@dataclass
class SubstrateForm:
    """What the substrate form holds. The note is in the panel's language."""

    code: str = ""
    name_cs: str = ""
    name_en: str = ""
    default_rating: SubstrateRating | None = None
    note: str = ""
    errors: dict[str, str] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        """Whether nothing was refused."""
        return not self.errors

    @property
    def name_i18n(self) -> dict[str, str]:
        """The name in whichever languages were given."""
        return {
            language: value
            for language, value in (("cs", self.name_cs), ("en", self.name_en))
            if value
        }


def form_of_substrate(substrate: Substrate, language: str) -> SubstrateForm:
    """Fill the substrate form from one already written down."""
    names = substrate.name_i18n or {}
    return SubstrateForm(
        code=substrate.code,
        name_cs=names.get("cs", ""),
        name_en=names.get("en", ""),
        default_rating=substrate.default_rating,
        note=(substrate.note_i18n or {}).get(language, ""),
    )


def parse_substrate_form(data: Mapping[str, Any]) -> SubstrateForm:
    """Read the substrate form."""
    form = SubstrateForm()
    errors = form.errors
    form.code = str(data.get("code") or "").strip()
    # The fields carry the same limit, so only a hand-made post is cut short.
    form.name_cs = str(data.get("name_cs") or "").strip()[:MAX_NAME_LENGTH]
    form.name_en = str(data.get("name_en") or "").strip()[:MAX_NAME_LENGTH]
    form.note = str(data.get("note") or "").strip()

    if not form.code:
        errors["code"] = gettext(ERROR_REQUIRED)
    elif not CODE_PATTERN.match(form.code):
        errors["code"] = gettext(ERROR_CODE_SHAPE)
    if not form.name_cs and not form.name_en:
        errors["name_cs"] = gettext(ERROR_NAME_NEEDED)
    raw = str(data.get("default_rating") or "").strip()
    if raw:
        form.default_rating = _rating_of(raw)
        if form.default_rating is None:
            errors["default_rating"] = gettext(ERROR_NOT_A_CHOICE)
    if len(form.note) > MAX_NOTE:
        errors["note"] = gettext(ERROR_NOTE_TOO_LONG)
    return form


def write_substrate(substrate: Substrate, form: SubstrateForm, language: str) -> None:
    """Put the form on a substrate, keeping the note in the other language."""
    notes = dict(substrate.note_i18n or {})
    if form.note:
        notes[language] = form.note
    else:
        notes.pop(language, None)
    substrate.code = form.code
    substrate.name_i18n = form.name_i18n
    substrate.default_rating = form.default_rating
    substrate.note_i18n = notes or None
    substrate.customised = True


@dataclass(frozen=True)
class RatingLine:
    """One row of the ratings form: a verdict on a substrate for one species."""

    substrate: Substrate
    rating: SubstrateRating | None
    note: str


@dataclass
class RatingsForm:
    """What the ratings form of one species holds, one line per substrate."""

    lines: list[RatingLine]
    errors: dict[int, str] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        """Whether nothing was refused."""
        return not self.errors


def ratings_form_of(session: Session, species: Species, language: str) -> RatingsForm:
    """Fill the ratings form with what the species has, a line per substrate."""
    lines = _lines(session, species.id)
    found: list[RatingLine] = []
    for substrate in every(session):
        line = lines.get(substrate.id)
        found.append(
            RatingLine(
                substrate=substrate,
                rating=line.rating if line is not None else None,
                note=(line.note_i18n or {}).get(language, "") if line is not None else "",
            )
        )
    return RatingsForm(lines=found)


def parse_ratings_form(data: Mapping[str, Any], substrates: list[Substrate]) -> RatingsForm:
    """Read the ratings form, one rating and one note per substrate.

    An empty rating means the species has no verdict of its own, and the
    substrate's own - if it has one - holds.
    """
    form = RatingsForm(lines=[])
    for substrate in substrates:
        raw = str(data.get(f"rating_{substrate.id}") or "").strip()
        note = str(data.get(f"note_{substrate.id}") or "").strip()
        rating: SubstrateRating | None = None
        if raw:
            rating = _rating_of(raw)
            if rating is None:
                form.errors[substrate.id] = gettext(ERROR_NOT_A_RATING)
        if len(note) > MAX_NOTE:
            form.errors[substrate.id] = gettext(ERROR_NOTE_TOO_LONG)
        elif note and not raw and substrate.id not in form.errors:
            form.errors[substrate.id] = gettext(ERROR_NOTE_WITHOUT_ROLE)
        form.lines.append(RatingLine(substrate=substrate, rating=rating, note=note))
    return form


def save_ratings(session: Session, species: Species, form: RatingsForm, language: str) -> int:
    """Write the form over the species' ratings and return how many lines changed.

    As with the diet, only a line that changed becomes the keeper's, a shipped
    line taken away is remembered as taken away, and the note is edited in the
    panel's language only.
    """
    existing = _lines(session, species.id)
    changed = 0
    for entry in form.lines:
        line = existing.get(entry.substrate.id)
        if entry.rating is None:
            if line is None:
                continue
            if line.source is RecordSource.BUILTIN:
                dismiss(
                    session,
                    DISMISSED_SPECIES_SUBSTRATE,
                    substrate_key(species.code, entry.substrate.code),
                )
            session.delete(line)
            changed += 1
            continue

        notes = dict(line.note_i18n or {}) if line is not None else {}
        if entry.note:
            notes[language] = entry.note
        else:
            notes.pop(language, None)
        if line is None:
            session.add(
                SpeciesSubstrate(
                    species_id=species.id,
                    substrate_id=entry.substrate.id,
                    rating=entry.rating,
                    note_i18n=notes or None,
                    source=RecordSource.OWN,
                    customised=False,
                )
            )
            changed += 1
            continue
        if line.rating is entry.rating and (line.note_i18n or None) == (notes or None):
            continue
        line.rating = entry.rating
        line.note_i18n = notes or None
        line.customised = True
        changed += 1
    session.flush()
    return changed


__all__ = [
    "ERROR_NOT_A_RATING",
    "RATINGS",
    "Choice",
    "Clash",
    "Entry",
    "RatingLine",
    "RatingsForm",
    "SubstrateForm",
    "Verdict",
    "by_name",
    "choices_for",
    "clashes",
    "delete",
    "entry_of",
    "every",
    "form_of_substrate",
    "listing",
    "occupants",
    "parse_ratings_form",
    "parse_substrate_form",
    "ratings_form_of",
    "save_ratings",
    "verdict_on",
    "verdicts",
    "write_substrate",
]
