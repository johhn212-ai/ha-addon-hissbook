"""Composing the readable morph name of an animal from the genes it carries."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import Inheritance, Zygosity
from app.i18n import N_, gettext
from app.models import AnimalGene, Gene, GeneComplex, GeneLine, NamedCombo

NORMAL: Final[str] = N_("Normal")
SUPER_PREFIX: Final[str] = N_("Super {gene}")
HET_PREFIX: Final[str] = N_("het {gene}")
POSSIBLE_HET: Final[str] = N_("{percent}% poss het {gene}")

VISIBLE_ZYGOSITIES: Final[frozenset[Zygosity]] = frozenset({Zygosity.SINGLE, Zygosity.SUPER})
DOMINANT_INHERITANCE: Final[frozenset[Inheritance]] = frozenset(
    {Inheritance.INCOMPLETE_DOMINANT, Inheritance.DOMINANT}
)


@dataclass(frozen=True)
class CarriedGene:
    """One gene an animal carries, with how it carries it.

    `line` is the strain of the gene the animal is, where the keeper knows it,
    and `line_verified` whether that is on paper or from a test rather than
    from a price list. `label` stands in for the gene's name in an outcome of a
    cross where one gene has been split into its lines, so that two kinds of
    het Desert Ghost can be told apart.
    """

    gene: Gene
    zygosity: Zygosity
    probability: int | None = None
    line: GeneLine | None = None
    line_verified: bool = False
    label: str | None = None

    @classmethod
    def of(cls, gene: Gene, animal_gene: AnimalGene, line: GeneLine | None = None) -> CarriedGene:
        """Build an entry from the stored rows."""
        return cls(
            gene=gene,
            zygosity=animal_gene.zygosity,
            probability=animal_gene.probability,
            line=line,
            line_verified=animal_gene.line_verified,
        )

    @property
    def name(self) -> str:
        """The name to print: the label of a split locus, otherwise the gene's own."""
        return self.label or self.gene.name


def locus_of(gene: Gene) -> str:
    """Return the locus a gene sits on: its complex's, or its own."""
    return f"complex:{gene.complex_id}" if gene.complex_id is not None else f"gene:{gene.id}"


@dataclass(frozen=True)
class PairRule:
    """What the hobby calls any two alleles of one complex."""

    name: str
    includes_super: bool


@dataclass(frozen=True)
class Naming:
    """The names a morph is spelled with beyond its genes' own.

    `combos` are named pairs of genes, the smaller id first (a gene paired with
    itself is its super form); `pairs` are the names of whole complexes, by
    complex id. A named pair wins over the complex's name.
    """

    combos: Mapping[tuple[int, int], str] = field(default_factory=dict)
    pairs: Mapping[int, PairRule] = field(default_factory=dict)

    def pair(self, first: Gene, second: Gene) -> str | None:
        """Return the name of two copies at one locus, if the hobby has one."""
        named = self.combos.get((min(first.id, second.id), max(first.id, second.id)))
        if named:
            return named
        if first.complex_id is None or first.complex_id != second.complex_id:
            return None
        rule = self.pairs.get(first.complex_id)
        if rule is None or (first.id == second.id and not rule.includes_super):
            return None
        return rule.name


def _copies(entry: CarriedGene) -> int:
    """How many copies of its gene an entry stands for: a super or a visual is two."""
    return 2 if entry.zygosity in {Zygosity.SUPER, Zygosity.VISUAL} else 1


def _grouped(carried: list[CarriedGene]) -> list[list[CarriedGene]]:
    """Group the entries by locus, in the order the loci first appear.

    A gene the calculator split into its lines is two loci, told apart by the
    lines' labels, so two hets of two lines never read as one visual.
    """
    groups: dict[tuple[str, str | None], list[CarriedGene]] = defaultdict(list)
    for entry in carried:
        groups[(locus_of(entry.gene), entry.label)].append(entry)
    return [sorted(entries, key=lambda item: item.gene.id) for entries in groups.values()]


def _visible_part(entries: list[CarriedGene], naming: Naming) -> list[str]:
    """Name what shows at a dominant locus: one gene, its super, or two alleles."""
    if len(entries) == 1 and entries[0].zygosity is Zygosity.SUPER:
        gene = entries[0].gene
        return [naming.pair(gene, gene) or gettext(SUPER_PREFIX).format(gene=gene.name)]
    if len(entries) == 2:  # a locus holds two alleles
        named = naming.pair(entries[0].gene, entries[1].gene)
        if named:
            return [named]
    return [entry.gene.name for entry in entries]


def _recessive_parts(
    entries: list[CarriedGene], naming: Naming
) -> tuple[list[str], list[str], list[str]]:
    """Name a recessive locus: a visual, a compound of two alleles, hets or possible hets."""
    visuals: list[str] = []
    hets: list[str] = []
    possible: list[str] = []
    certain = [entry for entry in entries if entry.zygosity is not Zygosity.POSSIBLE_HET]
    compound = (
        len(certain) == 2  # a locus holds two alleles
        and all(entry.zygosity is Zygosity.HET for entry in certain)
        and certain[0].gene.id != certain[1].gene.id
    )
    if compound:
        named = naming.pair(certain[0].gene, certain[1].gene)
        visuals.append(named or " ".join(entry.name for entry in certain))
    for entry in entries:
        if entry.zygosity is Zygosity.VISUAL:
            visuals.append(entry.name)
        elif entry.zygosity is Zygosity.HET and not compound:
            hets.append(gettext(HET_PREFIX).format(gene=entry.name))
        elif entry.zygosity is Zygosity.POSSIBLE_HET:
            possible.append(
                gettext(POSSIBLE_HET).format(percent=entry.probability, gene=entry.name)
            )
    return visuals, hets, possible


def compose_morph_name(carried: list[CarriedGene], naming: Naming) -> str:
    """Return the morph name in the order the specification prescribes.

    Line-bred colours and patterns first, then visible genes, then visual
    recessives, then full hets, then possible hets. Two copies at one locus
    are replaced by their hobby name when the reference data knows one, so
    Lesser with Mojave reads BEL and Albino with Candy, a het of each, reads
    Candino.
    """
    bred: list[str] = []
    visible: list[str] = []
    visuals: list[str] = []
    hets: list[str] = []
    possible: list[str] = []
    for entries in _grouped(carried):
        # A line-bred colour or pattern leads, as the hobby writes it: Red
        # Hypo Translucent, Coral Trans.
        bred.extend(
            entry.name for entry in entries if entry.gene.inheritance is Inheritance.POLYGENIC
        )
        shown = [
            entry
            for entry in entries
            if entry.gene.inheritance in DOMINANT_INHERITANCE
            and entry.zygosity in VISIBLE_ZYGOSITIES
        ]
        if shown:
            visible.extend(_visible_part(shown, naming))
        recessive = [entry for entry in entries if entry.gene.inheritance is Inheritance.RECESSIVE]
        if recessive:
            seen, carried_hets, maybe = _recessive_parts(recessive, naming)
            visuals.extend(seen)
            hets.extend(carried_hets)
            possible.extend(maybe)
    # Alphabetical within each part: the order of the rows in a database is
    # not the same in two installs, and a morph must read the same in both.
    parts = [
        *_sorted(bred),
        *_sorted(visible),
        *_sorted(visuals),
        *_sorted(hets),
        *_sorted(possible),
    ]
    return " ".join(parts) if parts else gettext(NORMAL)


def _sorted(parts: list[str]) -> list[str]:
    return sorted(parts, key=lambda part: (_sort_key(part), part))


def _sort_key(part: str) -> str:
    """Sort a het or a possible het by its gene, not by the words in front of it."""
    return re.sub(r"^(?:\d+% )?(?:poss )?het ", "", part).casefold()


def combo_lookup(combos: Iterable[NamedCombo], complexes: Iterable[GeneComplex] = ()) -> Naming:
    """Index the named combinations by their gene pair and the complexes by their id."""
    return Naming(
        combos={
            (min(combo.gene_a_id, combo.gene_b_id), max(combo.gene_a_id, combo.gene_b_id)): (
                combo.name
            )
            for combo in combos
        },
        pairs={
            item.id: PairRule(name=item.pair_name, includes_super=item.pair_includes_super)
            for item in complexes
            if item.pair_name
        },
    )


def load_naming(session: Session) -> Naming:
    """Read the named combinations and the names of the complexes."""
    return combo_lookup(session.scalars(select(NamedCombo)), session.scalars(select(GeneComplex)))


def complex_names(session: Session) -> dict[int, str]:
    """Return the name of every complex by its id, for screens that label a gene with it."""
    return {item.id: item.name for item in session.scalars(select(GeneComplex))}
