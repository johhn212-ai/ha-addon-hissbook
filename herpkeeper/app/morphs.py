"""Composing the readable morph name of an animal from the genes it carries."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Final

from app.enums import Inheritance, Zygosity
from app.i18n import N_, gettext
from app.models import AnimalGene, Gene, GeneLine, NamedCombo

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
    """Return the locus a gene sits on; a gene without a complex has its own."""
    return gene.complex or f"gene:{gene.id}"


def _combo_name(combos: dict[tuple[int, int], str], first: int, second: int) -> str | None:
    key = (min(first, second), max(first, second))
    return combos.get(key)


def _visible_parts(carried: list[CarriedGene], combos: dict[tuple[int, int], str]) -> list[str]:
    by_locus: dict[str, list[CarriedGene]] = defaultdict(list)
    for entry in carried:
        if entry.gene.inheritance in DOMINANT_INHERITANCE and entry.zygosity in VISIBLE_ZYGOSITIES:
            by_locus[locus_of(entry.gene)].append(entry)

    parts: list[str] = []
    for entries in by_locus.values():
        entries.sort(key=lambda item: item.gene.id)
        if len(entries) == 1 and entries[0].zygosity is Zygosity.SUPER:
            gene = entries[0].gene
            named = _combo_name(combos, gene.id, gene.id)
            parts.append(named or gettext(SUPER_PREFIX).format(gene=gene.name))
            continue
        if len(entries) == 2:
            named = _combo_name(combos, entries[0].gene.id, entries[1].gene.id)
            if named:
                parts.append(named)
                continue
        parts.extend(entry.gene.name for entry in entries)
    return parts


def _recessive_parts(carried: list[CarriedGene]) -> tuple[list[str], list[str], list[str]]:
    visuals: list[str] = []
    hets: list[str] = []
    possible: list[str] = []
    for entry in sorted(carried, key=lambda item: (item.gene.id, item.name)):
        if entry.gene.inheritance is not Inheritance.RECESSIVE:
            continue
        if entry.zygosity is Zygosity.VISUAL:
            visuals.append(entry.name)
        elif entry.zygosity is Zygosity.HET:
            hets.append(gettext(HET_PREFIX).format(gene=entry.name))
        elif entry.zygosity is Zygosity.POSSIBLE_HET:
            possible.append(
                gettext(POSSIBLE_HET).format(percent=entry.probability, gene=entry.name)
            )
    return visuals, hets, possible


def compose_morph_name(carried: list[CarriedGene], combos: dict[tuple[int, int], str]) -> str:
    """Return the morph name in the order the specification prescribes.

    Visible genes first, then visual recessives, then full hets, then possible
    hets. A pair of genes on one locus is replaced by its hobby name when the
    reference data knows one, so Lesser with Mojave reads BEL.
    """
    visible = _visible_parts(carried, combos)
    visuals, hets, possible = _recessive_parts(carried)
    parts = [*visible, *visuals, *hets, *possible]
    return " ".join(parts) if parts else gettext(NORMAL)


def combo_lookup(combos: list[NamedCombo]) -> dict[tuple[int, int], str]:
    """Index the named combinations by their gene pair, smaller id first."""
    return {
        (min(combo.gene_a_id, combo.gene_b_id), max(combo.gene_a_id, combo.gene_b_id)): combo.name
        for combo in combos
    }
