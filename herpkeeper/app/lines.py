"""Lines of a gene: can two animals of one name make a visual, and what to say when nobody knows.

The hobby sells Desert Ghost as one gene, although it came out of several
breeding projects, and sells an axanthic as one morph, although each project
built its own gene. Two animals of one name make a visual only when what they
carry is the same locus. When it is not, the whole clutch is double hets that
look normal and sell for a fraction, which on a male costing a month's wages is
the one question worth asking the seller.

Three things are decided here and nowhere else:

* *what is known*: two lines are one locus when they are the same line or when a
  shipped or keeper-written pair says so, and anything else is not known to be;
* *what the calculator counts*: lines that are known and not one locus are two
  genes, so the cross shows double hets instead of a visual that cannot hatch;
* *what to say*: a warning, never a refusal, because a keeper may know better
  than the data and a pairing is theirs to make.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import Confidence
from app.i18n import N_, gettext
from app.models import GeneLine, GeneLineCompatible
from app.morphs import CarriedGene


class WarningKind(StrEnum):
    """What a pairing's lines give cause to say."""

    INCOMPATIBLE = "incompatible"
    UNKNOWN_LINE = "unknown_line"
    UNVERIFIED = "unverified"
    DIFFERENT_GENES = "different_genes"
    REPORTED = "reported"


# Said as a warning, because the keeper may be about to waste a season, or as a
# note, because it explains a result without asking anything of them.
WARNING_KINDS: Final[frozenset[WarningKind]] = frozenset(
    {WarningKind.INCOMPATIBLE, WarningKind.UNKNOWN_LINE, WarningKind.UNVERIFIED}
)

BOTH: Final[str] = "both"
FEMALE: Final[str] = "female"
MALE: Final[str] = "male"

_INCOMPATIBLE: Final[str] = N_(
    "The female's {gene} is of the {female_line} line, the male's of the {male_line} line. "
    "Those lines are not known to be one gene, so no visual {gene} will hatch, only double "
    "hets. The calculator counts them as two genes."
)
_UNKNOWN_LINE: Final[dict[str, str]] = {
    BOTH: N_(
        "The line of {gene} is not recorded for either parent. Lines of {gene} are not all "
        "one gene: if the two differ, no visual {gene} will hatch, only double hets."
    ),
    FEMALE: N_(
        "The line of the female's {gene} is not recorded. Lines of {gene} are not all one "
        "gene: if hers differs from the male's, no visual {gene} will hatch, only double hets."
    ),
    MALE: N_(
        "The line of the male's {gene} is not recorded. Lines of {gene} are not all one "
        "gene: if his differs from the female's, no visual {gene} will hatch, only double hets."
    ),
}
_UNVERIFIED: Final[dict[str, str]] = {
    BOTH: N_(
        "Neither parent's {gene} is verified, by a DNA test or the breeder's paperwork. If "
        "the lines turn out to differ, no visual {gene} will hatch, only double hets."
    ),
    FEMALE: N_(
        "The female's {gene} is not verified, by a DNA test or the breeder's paperwork. If "
        "her line differs from the male's, no visual {gene} will hatch, only double hets."
    ),
    MALE: N_(
        "The male's {gene} is not verified, by a DNA test or the breeder's paperwork. If "
        "his line differs from the female's, no visual {gene} will hatch, only double hets."
    ),
}
_DIFFERENT_GENES: Final[str] = N_(
    "The female carries {female_genes}, the male {male_genes}. Those are different lines "
    "sold under one name, each a gene of its own, so no visual will hatch, only double hets."
)
_REPORTED: Final[dict[Confidence, str]] = {
    Confidence.MEDIUM: N_(
        "Breeders report the {first} and {second} lines of {gene} as compatible, but no "
        "test has proved it."
    ),
    Confidence.LOW: N_(
        "One breeder reports the {first} and {second} lines of {gene} as compatible, and "
        "nobody else has confirmed it."
    ),
}


@dataclass(frozen=True)
class LineWarning:
    """One thing to say about a pairing's lines."""

    kind: WarningKind
    gene_id: int
    text: str

    @property
    def is_warning(self) -> bool:
        """Whether it asks something of the keeper, rather than explaining a result."""
        return self.kind in WARNING_KINDS


@dataclass(frozen=True)
class LineRules:
    """What is known about which lines are one locus."""

    pairs: dict[tuple[int, int], GeneLineCompatible]
    genes_with_lines: frozenset[int]

    def has_lines(self, gene_id: int) -> bool:
        """Whether the gene is recorded in lines at all."""
        return gene_id in self.genes_with_lines

    def pair(self, first: GeneLine, second: GeneLine) -> GeneLineCompatible | None:
        """Return the record that two lines are compatible, if there is one."""
        return self.pairs.get((min(first.id, second.id), max(first.id, second.id)))

    def same_locus(self, first: GeneLine, second: GeneLine) -> bool:
        """Whether two lines are known to be one locus: the same line, or a recorded pair."""
        return first.id == second.id or self.pair(first, second) is not None


NO_RULES: Final[LineRules] = LineRules(pairs={}, genes_with_lines=frozenset())


def load_rules(session: Session) -> LineRules:
    """Read which genes have lines and which pairs of lines are one locus."""
    pairs = {
        (pair.line_a_id, pair.line_b_id): pair
        for pair in session.scalars(select(GeneLineCompatible))
    }
    genes = frozenset(session.scalars(select(GeneLine.gene_id).distinct()))
    return LineRules(pairs=pairs, genes_with_lines=genes)


def _grouped(carried: list[CarriedGene]) -> dict[str, dict[int, CarriedGene]]:
    """Return the genes with a line group that an animal carries, by group and gene."""
    groups: dict[str, dict[int, CarriedGene]] = {}
    for entry in carried:
        if entry.gene.line_group:
            groups.setdefault(entry.gene.line_group, {})[entry.gene.id] = entry
    return groups


def split_genes(
    mother: list[CarriedGene], father: list[CarriedGene], rules: LineRules
) -> frozenset[int]:
    """Return the genes the cross has to count as two, one per line.

    That is a gene both parents carry, with a line known for each, where the two
    lines are not known to be one locus. A parent whose line is not recorded
    keeps the gene as one, which is the optimistic reading and the one the
    warning exists to qualify.
    """
    father_by_gene = {entry.gene.id: entry for entry in father}
    split: set[int] = set()
    for entry in mother:
        other = father_by_gene.get(entry.gene.id)
        if other is None or entry.line is None or other.line is None:
            continue
        if not rules.same_locus(entry.line, other.line):
            split.add(entry.gene.id)
    return frozenset(split)


def _side(female_ok: bool, male_ok: bool) -> str | None:
    """Return which of the parents falls short, or None when neither does."""
    if not female_ok and not male_ok:
        return BOTH
    if not female_ok:
        return FEMALE
    if not male_ok:
        return MALE
    return None


def _shared(female: CarriedGene, male: CarriedGene, rules: LineRules) -> list[LineWarning]:
    """Say what is in doubt about one gene both parents carry."""
    gene = female.gene
    name = gene.name
    found: list[LineWarning] = []

    if rules.has_lines(gene.id):
        unknown = _side(female.line is not None, male.line is not None)
        if unknown is not None:
            text = gettext(_UNKNOWN_LINE[unknown]).format(gene=name)
            return [LineWarning(WarningKind.UNKNOWN_LINE, gene.id, text)]
        assert female.line is not None  # noqa: S101 - narrowed by the check above
        assert male.line is not None  # noqa: S101
        if not rules.same_locus(female.line, male.line):
            text = gettext(_INCOMPATIBLE).format(
                gene=name, female_line=female.line.name, male_line=male.line.name
            )
            return [LineWarning(WarningKind.INCOMPATIBLE, gene.id, text)]
        pair = rules.pair(female.line, male.line)
        if pair is not None and pair.confidence in _REPORTED:
            text = gettext(_REPORTED[pair.confidence]).format(
                first=female.line.name, second=male.line.name, gene=name
            )
            found.append(LineWarning(WarningKind.REPORTED, gene.id, text))

    unverified = _side(female.line_verified, male.line_verified)
    if unverified is not None:
        text = gettext(_UNVERIFIED[unverified]).format(gene=name)
        found.append(LineWarning(WarningKind.UNVERIFIED, gene.id, text))
    return found


def pairing_warnings(
    mother: list[CarriedGene], father: list[CarriedGene], rules: LineRules
) -> list[LineWarning]:
    """Return what a pairing's lines give cause to say, the warnings first.

    Nothing is said of a gene only one parent carries, nor of one with no line
    group: for those the origin makes no difference to what hatches.
    """
    female_groups = _grouped(mother)
    male_groups = _grouped(father)
    found: list[LineWarning] = []
    for group in sorted(female_groups.keys() & male_groups.keys()):
        females, males = female_groups[group], male_groups[group]
        shared = sorted(females.keys() & males.keys())
        if not shared:
            first = min(females.values(), key=lambda item: item.gene.id)
            text = gettext(_DIFFERENT_GENES).format(
                female_genes=", ".join(
                    entry.gene.name for entry in sorted(females.values(), key=_by_gene)
                ),
                male_genes=", ".join(
                    entry.gene.name for entry in sorted(males.values(), key=_by_gene)
                ),
            )
            found.append(LineWarning(WarningKind.DIFFERENT_GENES, first.gene.id, text))
            continue
        for gene_id in shared:
            found.extend(_shared(females[gene_id], males[gene_id], rules))
    found.sort(key=lambda item: not item.is_warning)
    return found


def _by_gene(entry: CarriedGene) -> int:
    return entry.gene.id
