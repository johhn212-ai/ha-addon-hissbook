"""What a species is given of calcium, vitamin D3 and the rest, as the sources say.

The care sheet said "dust with calcium" in the middle of a paragraph about food,
and how often - for a hatchling, for a gravid female, with UVB or without - was
left to the keeper to dig out of the sources. This keeps it where it can be
read at a glance: one line per species and topic, with the advice, how the
supplement is given, how often by stage of life, what goes wrong when it is
overdone, and the sources the line was read in.

Three decisions shape the module.

*A topic with no line is unknown, not "not needed".* "Not needed" is an advice
of its own, and a snake's card says it in as many words. A millipede with no
line on D3 is one nobody has written anything down for.

*A line the keeper changes becomes theirs, and only that line.* As with the
diet, correcting how often a gravid female gets calcium is no judgement on the
advice about D3, which keeps receiving corrections from the seed.

*The sources stay with the line.* A keeper who changes a shipped line keeps the
sources it was shipped with, and the card says the line was changed, so nobody
reads the keeper's words as the sources'.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import RecordSource, SupplementAdvice, SupplementTopic
from app.i18n import N_, collation_key, gettext, local_text
from app.models import Species, SpeciesSupplement
from app.seeding import DISMISSED_SUPPLEMENT, dismiss, supplement_key

TOPICS: Final[tuple[SupplementTopic, ...]] = tuple(SupplementTopic)
ADVICES: Final[tuple[SupplementAdvice, ...]] = tuple(SupplementAdvice)
# The texts of one line, in the order the card reads them.
TEXTS: Final[tuple[str, ...]] = ("how", "young", "adult", "breeding", "note")

MAX_TEXT: Final[int] = 400
ERROR_NOT_AN_ADVICE: Final[str] = N_("Choose one of the offered answers.")
ERROR_TEXT_TOO_LONG: Final[str] = N_("A text is at most 400 characters.")
ERROR_TEXT_WITHOUT_ADVICE: Final[str] = N_(
    "The texts need an answer to belong to. Choose one, or clear the texts."
)


def supplements_of(session: Session, species: Species) -> list[SpeciesSupplement]:
    """Return a species' lines, in the order the topics are written."""
    lines = session.scalars(
        select(SpeciesSupplement).where(SpeciesSupplement.species_id == species.id)
    )
    return sorted(lines, key=lambda line: TOPICS.index(line.topic))


def edited(line: SpeciesSupplement) -> bool:
    """Whether the words on the line are the keeper's rather than the sources'."""
    return line.source is not RecordSource.BUILTIN or line.customised


@dataclass(frozen=True)
class MatrixRow:
    """One species on the overview, with its line on each topic, if any."""

    species: Species
    cells: dict[SupplementTopic, SpeciesSupplement]


@dataclass(frozen=True)
class Matrix:
    """Every species that has any advice, against the topics any species has."""

    topics: list[SupplementTopic]
    rows: list[MatrixRow]
    # Species with no line at all, named so the gap is visible.
    unwritten: list[Species] = field(default_factory=list)


def matrix(session: Session) -> Matrix:
    """Return the overview of supplements, species in the order the catalogue lists them."""
    by_species: dict[int, dict[SupplementTopic, SpeciesSupplement]] = {}
    for line in session.scalars(select(SpeciesSupplement)):
        by_species.setdefault(line.species_id, {})[line.topic] = line
    species = sorted(
        session.scalars(select(Species)),
        key=lambda one: collation_key(local_text(one.name_i18n)),
    )
    rows = [
        MatrixRow(species=one, cells=by_species[one.id]) for one in species if one.id in by_species
    ]
    used = {topic for row in rows for topic in row.cells}
    return Matrix(
        topics=[topic for topic in TOPICS if topic in used],
        rows=rows,
        unwritten=[one for one in species if one.id not in by_species],
    )


@dataclass(frozen=True)
class SupplementLine:
    """One block of the form: an answer on a topic, or none, and its texts."""

    topic: SupplementTopic
    advice: SupplementAdvice | None
    texts: dict[str, str]


@dataclass
class SupplementForm:
    """What the form holds, one block per topic in the order topics are written."""

    lines: list[SupplementLine]
    errors: dict[SupplementTopic, str] = field(default_factory=dict)

    @property
    def valid(self) -> bool:
        """Whether nothing was refused."""
        return not self.errors


def _local(texts: dict[str, str] | None, language: str) -> str:
    return (texts or {}).get(language, "")


def form_of(session: Session, species: Species, language: str) -> SupplementForm:
    """Fill the form from what the species has, a block for every topic."""
    written = {line.topic: line for line in supplements_of(session, species)}
    lines: list[SupplementLine] = []
    for topic in TOPICS:
        line = written.get(topic)
        if line is None:
            lines.append(SupplementLine(topic=topic, advice=None, texts=dict.fromkeys(TEXTS, "")))
            continue
        lines.append(
            SupplementLine(
                topic=topic,
                advice=line.advice,
                texts={name: _local(getattr(line, f"{name}_i18n"), language) for name in TEXTS},
            )
        )
    return SupplementForm(lines=lines)


def parse_form(data: Mapping[str, Any]) -> SupplementForm:
    """Read the form, one answer and five texts per topic.

    Texts with no answer are refused rather than dropped: they are words the
    keeper typed, and losing them without a word is worse than asking.
    """
    form = SupplementForm(lines=[])
    for topic in TOPICS:
        raw = str(data.get(f"advice_{topic.value}") or "").strip()
        texts = {name: str(data.get(f"{name}_{topic.value}") or "").strip() for name in TEXTS}
        advice: SupplementAdvice | None = None
        if raw:
            try:
                advice = SupplementAdvice(raw)
            except ValueError:
                form.errors[topic] = gettext(ERROR_NOT_AN_ADVICE)
        if any(len(text) > MAX_TEXT for text in texts.values()):
            form.errors[topic] = gettext(ERROR_TEXT_TOO_LONG)
        elif any(texts.values()) and advice is None and topic not in form.errors:
            form.errors[topic] = gettext(ERROR_TEXT_WITHOUT_ADVICE)
        form.lines.append(SupplementLine(topic=topic, advice=advice, texts=texts))
    return form


def _merged(stored: dict[str, str] | None, text: str, language: str) -> dict[str, str] | None:
    """Write the text in the language the form was read in, keeping the other one."""
    merged = dict(stored or {})
    if text:
        merged[language] = text
    else:
        merged.pop(language, None)
    return merged or None


def save(session: Session, species: Species, form: SupplementForm, language: str) -> int:
    """Write the form over the species' lines and return how many changed.

    Only a line that changed becomes the keeper's. A shipped line cleared from
    the form is remembered as taken away, or the next start would put it back.
    The texts are edited in the language the form is read in, and the other
    language is kept, for the reason the care sheet's is.
    """
    existing = {line.topic: line for line in supplements_of(session, species)}
    changed = 0
    for entry in form.lines:
        line = existing.get(entry.topic)
        if entry.advice is None:
            if line is None:
                continue
            if line.source is RecordSource.BUILTIN:
                dismiss(session, DISMISSED_SUPPLEMENT, supplement_key(species.code, entry.topic))
            session.delete(line)
            changed += 1
            continue

        values = {
            f"{name}_i18n": _merged(
                getattr(line, f"{name}_i18n") if line is not None else None,
                entry.texts.get(name, ""),
                language,
            )
            for name in TEXTS
        }
        if line is None:
            session.add(
                SpeciesSupplement(
                    species_id=species.id,
                    topic=entry.topic,
                    advice=entry.advice,
                    sources=None,
                    source=RecordSource.OWN,
                    customised=False,
                    **values,
                )
            )
            changed += 1
            continue
        if line.advice is entry.advice and all(
            getattr(line, key) == value for key, value in values.items()
        ):
            continue
        line.advice = entry.advice
        for key, value in values.items():
            setattr(line, key, value)
        line.customised = True
        changed += 1
    session.flush()
    return changed


__all__ = [
    "ADVICES",
    "ERROR_NOT_AN_ADVICE",
    "ERROR_TEXT_TOO_LONG",
    "ERROR_TEXT_WITHOUT_ADVICE",
    "MAX_TEXT",
    "TEXTS",
    "TOPICS",
    "Matrix",
    "MatrixRow",
    "SupplementForm",
    "SupplementLine",
    "edited",
    "form_of",
    "matrix",
    "parse_form",
    "save",
    "supplements_of",
]
