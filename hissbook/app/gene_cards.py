"""The genes of a species: one card per gene, a list to find it in, and the picker's suggestions.

A keeper meets a gene under the name the seller wrote, which is often not the
one the catalogue uses: Black Axanthic is Axanthic (TSK), Bell Line DG is
Desert Ghost of the Bell line. The card puts in one place what the add-on
knows about a gene - how it is inherited, its complex and the other alleles of
it, the pairs the hobby names, what is reported for genotypes with it, its
lines, who produced it, its other names and where all that was read - and the
animals of the keeper's own that carry it.

The search folds what is typed the way the catalogue folds an alias
(app.catalogue_keys.fold), so case, accents and punctuation make no
difference, and it looks in the gene's name, its abbreviation, its live
aliases and the names of its lines. A withdrawn gene is never suggested: an
animal that already carries one keeps it, a new one is not given it.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Final

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.animals import morph_names
from app.catalogue_keys import fold
from app.enums import Confidence, Inheritance, IssueZygosity, Zygosity
from app.genotype_issues import SEVERITY, Issue
from app.i18n import N_, gettext, local_text
from app.models import (
    Animal,
    AnimalGene,
    ComboWarning,
    Gene,
    GeneAlias,
    GeneComplex,
    GeneLine,
    GeneLineCompatible,
    NamedCombo,
    Species,
)

# How many suggestions the picker shows at most; more is a list nobody reads.
SUGGESTIONS: Final[int] = 12
# The longest query the search reads; a name of the catalogue is shorter.
MAX_QUERY: Final[int] = 64
MORPHPEDIA: Final[re.Pattern[str]] = re.compile(r"^https://www\.morphmarket\.com/morphpedia/")

_INHERITANCE: Final[dict[Inheritance, str]] = {
    Inheritance.RECESSIVE: N_("Recessive"),
    Inheritance.INCOMPLETE_DOMINANT: N_("Incomplete dominant"),
    Inheritance.DOMINANT: N_("Dominant"),
    Inheritance.POLYGENIC: N_("Line-bred (polygenic)"),
}
_COPIES: Final[dict[IssueZygosity, str]] = {
    # One copy of a dominant gene is the gene, as the hobby writes it.
    IssueZygosity.SINGLE: "%(gene)s",
    IssueZygosity.SUPER: N_("Super %(gene)s"),
    IssueZygosity.VISUAL: N_("%(gene)s (visual)"),
    IssueZygosity.ANY: "%(gene)s",
}


def inheritance_label(inheritance: Inheritance | str) -> str:
    """Return how a gene is inherited, in words."""
    return gettext(_INHERITANCE[Inheritance(inheritance)])


def _copies(name: str, zygosity: IssueZygosity) -> str:
    template = _COPIES[zygosity]
    return gettext(template) % {"gene": name} if template != "%(gene)s" else name


def _sources(value: Iterable[object] | None) -> tuple[tuple[str, str], ...]:
    """Return sources as (title, link) pairs; a source without a link keeps its title."""
    found: list[tuple[str, str]] = []
    for entry in value or ():
        if isinstance(entry, dict):
            title = str(entry.get("title") or entry.get("url") or "")
            if title:
                found.append((title, str(entry.get("url") or "")))
    return tuple(found)


# The search


def _score(query: str, candidate: str) -> int | None:
    """How well a folded name answers a folded query: lower is better, None not at all."""
    if not candidate:
        return None
    if candidate == query:
        return 0
    if candidate.startswith(query):
        return 1
    if f" {query}" in f" {candidate}":
        return 2
    if query in candidate:
        return 3
    return None


# What a name found is: the gene's own name first, then a line, then an alias.
_BY_NAME: Final[int] = 0
_BY_LINE: Final[int] = 1
_BY_ALIAS: Final[int] = 2


@dataclass(frozen=True)
class Suggestion:
    """A gene the picker offers for what was typed, and the name it was found by."""

    gene_id: int
    gene_name: str
    complex_name: str | None
    line_id: int | None
    line_name: str | None
    # The alias that matched, where the gene was found by one.
    alias: str | None
    rank: tuple[int, int, str, str]


@dataclass(frozen=True)
class _Names:
    """The searchable names of the live genes of one species."""

    genes: dict[int, Gene]
    complexes: dict[int, str]
    lines: dict[int, list[GeneLine]]
    aliases: dict[int, list[GeneAlias]]


def _names(session: Session, species_id: int) -> _Names:
    genes = {
        gene.id: gene
        for gene in session.scalars(
            select(Gene).where(Gene.species_id == species_id, Gene.deprecated.is_(False))
        )
    }
    lines: dict[int, list[GeneLine]] = defaultdict(list)
    aliases: dict[int, list[GeneAlias]] = defaultdict(list)
    if genes:
        for line in session.scalars(
            select(GeneLine).where(GeneLine.gene_id.in_(genes)).order_by(GeneLine.id)
        ):
            lines[line.gene_id].append(line)
        for alias in session.scalars(
            select(GeneAlias)
            .where(GeneAlias.species_id == species_id, GeneAlias.deprecated.is_(False))
            .order_by(GeneAlias.id)
        ):
            if alias.gene_id in genes:
                aliases[alias.gene_id].append(alias)
    complexes = {
        item.id: item.name
        for item in session.scalars(select(GeneComplex).where(GeneComplex.species_id == species_id))
    }
    return _Names(genes=genes, complexes=complexes, lines=lines, aliases=aliases)


def _offer(
    found: dict[tuple[int, int | None], Suggestion],
    names: _Names,
    gene: Gene,
    score: int,
    kind: int,
    line: GeneLine | None = None,
    alias: str | None = None,
) -> None:
    rank = (score, kind, gene.name.casefold(), line.name.casefold() if line else "")
    place = (gene.id, line.id if line else None)
    held = found.get(place)
    if held is not None and held.rank <= rank:
        return
    found[place] = Suggestion(
        gene_id=gene.id,
        gene_name=gene.name,
        complex_name=names.complexes.get(gene.complex_id) if gene.complex_id else None,
        line_id=line.id if line else None,
        line_name=line.name if line else None,
        alias=alias,
        rank=rank,
    )


def suggest(
    session: Session, species_id: int, query: str, limit: int = SUGGESTIONS
) -> list[Suggestion]:
    """Return the live genes of a species that answer what was typed, the best first.

    An exact name comes before one that starts with what was typed, which comes
    before a word that does and before a name that merely contains it; on equal
    terms the gene's own name comes before a line and a line before an alias.
    """
    wanted = fold(query[:MAX_QUERY])
    if not wanted:
        return []
    names = _names(session, species_id)
    found: dict[tuple[int, int | None], Suggestion] = {}
    for gene in names.genes.values():
        for own in (gene.name, gene.abbrev or ""):
            score = _score(wanted, fold(own))
            if score is not None:
                _offer(found, names, gene, score, _BY_NAME)
        for line in names.lines.get(gene.id, ()):
            score = _score(wanted, fold(line.name))
            if score is not None:
                _offer(found, names, gene, score, _BY_LINE, line=line)
        for alias in names.aliases.get(gene.id, ()):
            score = _score(wanted, alias.folded)
            if score is not None:
                line = next(
                    (item for item in names.lines.get(gene.id, ()) if item.id == alias.line_id),
                    None,
                )
                _offer(found, names, gene, score, _BY_ALIAS, line=line, alias=alias.name)
    return sorted(found.values(), key=lambda item: item.rank)[: max(limit, 0)]


@dataclass(frozen=True)
class Resolved:
    """The gene a name stands for, and the line where the name says which."""

    gene: Gene
    line: GeneLine | None = None


def resolve(session: Session, species_id: int, text: str) -> Resolved | None:
    """Return the gene a name means exactly: its own name, its abbreviation or a live alias.

    The gene's own name wins over an alias; a withdrawn alias means nothing.
    A withdrawn gene is still found by its own name, since that is the gene the
    name means.
    """
    wanted = fold(text[:MAX_QUERY])
    if not wanted:
        return None
    for gene in session.scalars(
        select(Gene).where(Gene.species_id == species_id).order_by(Gene.deprecated, Gene.id)
    ):
        if wanted in {fold(gene.name), fold(gene.abbrev or "")}:
            return Resolved(gene=gene)
    alias = session.scalar(
        select(GeneAlias).where(
            GeneAlias.species_id == species_id,
            GeneAlias.folded == wanted,
            GeneAlias.deprecated.is_(False),
        )
    )
    if alias is None:
        return None
    gene = session.get(Gene, alias.gene_id)
    if gene is None:
        return None
    line = session.get(GeneLine, alias.line_id) if alias.line_id is not None else None
    return Resolved(gene=gene, line=line)


# The list


@dataclass(frozen=True)
class GeneRow:
    """One gene in the list of a species."""

    gene: Gene
    complex_name: str | None
    aliases: tuple[str, ...]
    sources: int
    owned: int

    @property
    def single_source(self) -> bool:
        """Whether the gene stands on one voice only."""
        return self.sources <= 1


def _owned_counts(session: Session, gene_ids: Sequence[int]) -> dict[int, int]:
    if not gene_ids:
        return {}
    statement = (
        select(AnimalGene.gene_id, func.count(func.distinct(AnimalGene.animal_id)))
        .join(Animal, Animal.id == AnimalGene.animal_id)
        .where(AnimalGene.gene_id.in_(gene_ids), Animal.deleted_at.is_(None))
        .group_by(AnimalGene.gene_id)
    )
    return {gene_id: count for gene_id, count in session.execute(statement)}  # noqa: C416


def gene_rows(session: Session, species: Species, query: str = "") -> list[GeneRow]:
    """Return the genes of a species by name, the withdrawn ones last.

    A query keeps the genes it finds by name, abbreviation, line or alias, the
    way the picker finds them, and the withdrawn ones by their own name.
    """
    genes = list(
        session.scalars(
            select(Gene)
            .where(Gene.species_id == species.id)
            .order_by(Gene.deprecated, func.lower(Gene.name), Gene.id)
        )
    )
    wanted = fold(query[:MAX_QUERY])
    if wanted:
        live = {item.gene_id for item in suggest(session, species.id, query, limit=len(genes))}
        genes = [
            gene
            for gene in genes
            if gene.id in live or (gene.deprecated and _score(wanted, fold(gene.name)) is not None)
        ]
    aliases: dict[int, list[str]] = defaultdict(list)
    for alias in session.scalars(
        select(GeneAlias)
        .where(GeneAlias.species_id == species.id, GeneAlias.deprecated.is_(False))
        .order_by(func.lower(GeneAlias.name))
    ):
        aliases[alias.gene_id].append(alias.name)
    complexes = {
        item.id: item.name
        for item in session.scalars(select(GeneComplex).where(GeneComplex.species_id == species.id))
    }
    owned = _owned_counts(session, [gene.id for gene in genes])
    return [
        GeneRow(
            gene=gene,
            complex_name=complexes.get(gene.complex_id) if gene.complex_id else None,
            aliases=tuple(aliases.get(gene.id, ())),
            sources=len(_sources(gene.sources)),
            owned=owned.get(gene.id, 0),
        )
        for gene in genes
    ]


@dataclass(frozen=True)
class SpeciesGenes:
    """A species that has genes, and how many."""

    species: Species
    genes: int
    owned: int


def species_with_genes(session: Session) -> list[SpeciesGenes]:
    """Return every species with genes recorded, by name."""
    counts = dict(
        session.execute(
            select(Gene.species_id, func.count())
            .where(Gene.deprecated.is_(False))
            .group_by(Gene.species_id)
        ).all()
    )
    owned = dict(
        session.execute(
            select(Gene.species_id, func.count(func.distinct(AnimalGene.animal_id)))
            .join(AnimalGene, AnimalGene.gene_id == Gene.id)
            .join(Animal, Animal.id == AnimalGene.animal_id)
            .where(Animal.deleted_at.is_(None))
            .group_by(Gene.species_id)
        ).all()
    )
    found = [
        SpeciesGenes(species=species, genes=counts[species.id], owned=owned.get(species.id, 0))
        for species in session.scalars(select(Species).where(Species.id.in_(counts)))
    ]
    return sorted(found, key=lambda item: local_text(item.species.name_i18n).casefold())


# The card


@dataclass(frozen=True)
class NamedPair:
    """A pair the hobby names that this gene is one half of."""

    name: str
    other: Gene
    sources: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class ReportedIssue:
    """What is reported for a genotype with this gene, and which genotype."""

    genotype: str
    issue: Issue


@dataclass(frozen=True)
class CompatibleLine:
    """Another line of the gene that is reported to be the same locus."""

    line: GeneLine
    confidence: Confidence
    sources: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class LineEntry:
    """One line of the gene and the lines it is reported compatible with."""

    line: GeneLine
    note: str
    sources: tuple[tuple[str, str], ...]
    compatible: tuple[CompatibleLine, ...]


@dataclass(frozen=True)
class AliasEntry:
    """Another name of the gene, the line it names and where it was read."""

    name: str
    line: GeneLine | None
    sources: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class OwnedAnimal:
    """An animal of the keeper's that carries the gene, and how."""

    animal: Animal
    morph: str
    zygosity: Zygosity
    probability: int | None
    line: GeneLine | None
    line_verified: bool


@dataclass(frozen=True)
class GeneCard:
    """Everything the add-on knows about one gene."""

    gene: Gene
    species: Species
    complex: GeneComplex | None
    members: tuple[Gene, ...]
    pairs: tuple[NamedPair, ...]
    issues: tuple[ReportedIssue, ...]
    lines: tuple[LineEntry, ...]
    # Genes sold under the same hobby name but on loci of their own (the axanthics).
    siblings: tuple[Gene, ...]
    aliases: tuple[AliasEntry, ...]
    sources: tuple[tuple[str, str], ...]
    dispute: str
    dispute_sources: tuple[tuple[str, str], ...]
    owned: tuple[OwnedAnimal, ...]

    @property
    def single_source(self) -> bool:
        """Whether the gene stands on one voice only."""
        return len(self.sources) <= 1

    @property
    def morphpedia(self) -> str | None:
        """The gene's page in Morphpedia, where one of its sources is it."""
        return next((url for _, url in self.sources if MORPHPEDIA.match(url)), None)


def _genotype(warning: ComboWarning, genes: dict[int, Gene]) -> str:
    first = genes[warning.gene_a_id]
    parts = [_copies(first.name, warning.zygosity_a)]
    if warning.gene_b_id is not None and warning.zygosity_b is not None:
        parts.append(_copies(genes[warning.gene_b_id].name, warning.zygosity_b))
    return " \N{MULTIPLICATION SIGN} ".join(parts)


def _issues(session: Session, gene: Gene) -> tuple[ReportedIssue, ...]:
    warnings = list(
        session.scalars(
            select(ComboWarning)
            .where(or_(ComboWarning.gene_a_id == gene.id, ComboWarning.gene_b_id == gene.id))
            .order_by(ComboWarning.id)
        )
    )
    named = {gene.id}
    named.update(warning.gene_a_id for warning in warnings)
    named.update(warning.gene_b_id for warning in warnings if warning.gene_b_id is not None)
    genes = {item.id: item for item in session.scalars(select(Gene).where(Gene.id.in_(named)))}
    found = [
        ReportedIssue(
            genotype=_genotype(warning, genes),
            issue=Issue(
                key=warning.catalog_key or f"own:{warning.id}",
                kind=warning.kind,
                confidence=warning.confidence,
                text=local_text(warning.text_i18n),
                sex=warning.sex,
                sources=tuple((title, url) for title, url in _sources(warning.sources) if url),
            ),
        )
        for warning in warnings
    ]
    return tuple(sorted(found, key=lambda item: (SEVERITY[item.issue.kind], item.genotype)))


def _pairs(session: Session, gene: Gene) -> tuple[NamedPair, ...]:
    combos = list(
        session.scalars(
            select(NamedCombo).where(
                or_(NamedCombo.gene_a_id == gene.id, NamedCombo.gene_b_id == gene.id)
            )
        )
    )
    others = {
        item.id: item
        for item in session.scalars(
            select(Gene).where(
                Gene.id.in_(
                    {combo.gene_a_id for combo in combos} | {combo.gene_b_id for combo in combos}
                )
            )
        )
    }
    found = [
        NamedPair(
            name=combo.name,
            other=others[combo.gene_b_id if combo.gene_a_id == gene.id else combo.gene_a_id],
            sources=_sources(combo.sources),
        )
        for combo in combos
    ]
    return tuple(sorted(found, key=lambda item: item.name.casefold()))


def _lines(session: Session, gene: Gene) -> tuple[LineEntry, ...]:
    lines = list(
        session.scalars(select(GeneLine).where(GeneLine.gene_id == gene.id).order_by(GeneLine.id))
    )
    if not lines:
        return ()
    by_id = {line.id: line for line in lines}
    compatible: dict[int, list[CompatibleLine]] = defaultdict(list)
    for pair in session.scalars(
        select(GeneLineCompatible).where(GeneLineCompatible.line_a_id.in_(by_id))
    ):
        first, second = by_id.get(pair.line_a_id), by_id.get(pair.line_b_id)
        if first is None or second is None:
            continue
        sources = _sources(pair.sources)
        compatible[first.id].append(CompatibleLine(second, pair.confidence, sources))
        compatible[second.id].append(CompatibleLine(first, pair.confidence, sources))
    return tuple(
        LineEntry(
            line=line,
            note=local_text(line.note_i18n),
            sources=_sources(line.sources),
            compatible=tuple(
                sorted(compatible.get(line.id, ()), key=lambda item: item.line.name.casefold())
            ),
        )
        for line in sorted(lines, key=lambda item: item.name.casefold())
    )


def _owned(session: Session, gene: Gene) -> tuple[OwnedAnimal, ...]:
    rows = session.execute(
        select(AnimalGene, Animal, GeneLine)
        .join(Animal, Animal.id == AnimalGene.animal_id)
        .outerjoin(GeneLine, GeneLine.id == AnimalGene.line_id)
        .where(AnimalGene.gene_id == gene.id, Animal.deleted_at.is_(None))
        .order_by(Animal.uid)
    ).all()
    morphs = morph_names(session, [animal.id for _, animal, _ in rows])
    return tuple(
        OwnedAnimal(
            animal=animal,
            morph=morphs.get(animal.id, ""),
            zygosity=carried.zygosity,
            probability=carried.probability,
            line=line,
            line_verified=carried.line_verified,
        )
        for carried, animal, line in rows
    )


def card_of(session: Session, gene: Gene) -> GeneCard:
    """Gather everything the add-on knows about a gene, and who of the keeper's carries it."""
    species = session.get(Species, gene.species_id)
    if species is None:  # pragma: no cover - the foreign key holds it
        message = f"The gene {gene.id} names no species"
        raise LookupError(message)
    complex_row = session.get(GeneComplex, gene.complex_id) if gene.complex_id else None
    members: tuple[Gene, ...] = ()
    if complex_row is not None:
        members = tuple(
            session.scalars(
                select(Gene)
                .where(Gene.complex_id == complex_row.id, Gene.id != gene.id)
                .order_by(Gene.deprecated, func.lower(Gene.name))
            )
        )
    siblings: tuple[Gene, ...] = ()
    if gene.line_group:
        siblings = tuple(
            session.scalars(
                select(Gene)
                .where(
                    Gene.species_id == gene.species_id,
                    Gene.line_group == gene.line_group,
                    Gene.id != gene.id,
                    Gene.deprecated.is_(False),
                )
                .order_by(func.lower(Gene.name))
            )
        )
    lines = {
        line.id: line
        for line in session.scalars(select(GeneLine).where(GeneLine.gene_id == gene.id))
    }
    aliases = tuple(
        AliasEntry(
            name=alias.name,
            line=lines.get(alias.line_id) if alias.line_id is not None else None,
            sources=_sources(alias.sources),
        )
        for alias in session.scalars(
            select(GeneAlias)
            .where(GeneAlias.gene_id == gene.id, GeneAlias.deprecated.is_(False))
            .order_by(func.lower(GeneAlias.name))
        )
    )
    return GeneCard(
        gene=gene,
        species=species,
        complex=complex_row,
        members=members,
        pairs=_pairs(session, gene),
        issues=_issues(session, gene),
        lines=_lines(session, gene),
        siblings=siblings,
        aliases=aliases,
        sources=_sources(gene.sources),
        dispute=local_text(gene.dispute_i18n),
        dispute_sources=_sources(gene.dispute_sources),
        owned=_owned(session, gene),
    )


__all__ = [
    "MAX_QUERY",
    "SUGGESTIONS",
    "AliasEntry",
    "CompatibleLine",
    "GeneCard",
    "GeneRow",
    "LineEntry",
    "NamedPair",
    "OwnedAnimal",
    "ReportedIssue",
    "Resolved",
    "SpeciesGenes",
    "Suggestion",
    "card_of",
    "gene_rows",
    "inheritance_label",
    "resolve",
    "species_with_genes",
    "suggest",
]
