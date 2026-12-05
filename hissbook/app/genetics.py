"""Working out what a pairing can produce, and what to call it.

A locus is a complex when the gene names one and the gene itself otherwise, so
Lesser and Mojave sit on one locus and Piebald sits alone on its own. Each
parent holds two alleles there, either a gene or the wild form, and each
offspring takes one from each parent: four combinations, a quarter apiece, and
the loci independent of one another.

The part that is easy to get wrong is not the arithmetic, it is what the
figures mean. A clutch is not a list of genotypes, it is a list of things a
keeper will see in a tub, and the hets they might carry are a probability
*given what is seen*. Two het parents make a quarter visual, and of the three
that are not visual, two in three carry the gene — which is why the hobby says
66% poss het and not 50%. That conditioning is the whole reason this module
groups by what is visible before it says anything about hets.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from itertools import product
from typing import Final

from sqlalchemy.orm import Session

from app.enums import Inheritance, Zygosity
from app.lines import NO_RULES, LineRules, load_rules, split_genes
from app.models import Gene, GeneLine
from app.morphs import CarriedGene, Naming, compose_morph_name, load_naming, locus_of

# The wild form of a locus: not a gene, so it is given an identifier no gene has.
WILD: Final[int] = 0

# A pairing of two heavily heterozygous animals can in principle produce
# hundreds of distinct outcomes. Beyond this many the table stops being
# something a keeper reads, so the caller is told rather than handed it.
MAX_OUTCOMES: Final[int] = 400

Alleles = tuple[int, int]


def _ordered(first: int, second: int) -> Alleles:
    """Return an allele pair in a fixed order, so equal pairs compare equal."""
    return (first, second) if first <= second else (second, first)


@dataclass(frozen=True)
class Locus:
    """One place on the chromosome and the genes that can sit there."""

    key: str
    genes: dict[int, Gene] = field(default_factory=dict)
    # Set where a gene has been split into its lines: this locus is that line's.
    line: GeneLine | None = None

    @property
    def recessive(self) -> bool:
        """Whether what sits here shows only with two copies."""
        return all(gene.inheritance is Inheritance.RECESSIVE for gene in self.genes.values())


@dataclass(frozen=True)
class Outcome:
    """One thing a keeper will see in a tub, and how likely it is."""

    name: str
    probability: float
    carried: list[CarriedGene]

    @property
    def percent(self) -> float:
        """The chance as a percentage."""
        return self.probability * 100


def _locus_key(entry: CarriedGene, split: frozenset[int]) -> str:
    """Return the locus an entry sits on, which is its line's when the gene is split."""
    if entry.gene.id in split and entry.line is not None:
        return f"{locus_of(entry.gene)}|line:{entry.line.id}"
    return locus_of(entry.gene)


def _parent_alleles(
    carried: list[CarriedGene], split: frozenset[int]
) -> dict[str, dict[Alleles, float]]:
    """Return, for each locus, what the parent can be holding and how likely.

    A possible het is the only reason a parent is not simply one genotype: it
    is a mixture of an animal that carries the gene and one that does not, and
    both have to be carried through the cross.
    """
    by_locus: dict[str, list[CarriedGene]] = defaultdict(list)
    for entry in carried:
        by_locus[_locus_key(entry, split)].append(entry)

    alleles: dict[str, dict[Alleles, float]] = {}
    for key, entries in by_locus.items():
        distribution: dict[Alleles, float] = {(WILD, WILD): 1.0}
        for entry in sorted(entries, key=lambda item: item.gene.id):
            gene_id = entry.gene.id
            if entry.zygosity in {Zygosity.VISUAL, Zygosity.SUPER}:
                copies = {(gene_id, gene_id): 1.0}
            elif entry.zygosity in {Zygosity.SINGLE, Zygosity.HET}:
                copies = {(gene_id, WILD): 1.0}
            elif entry.zygosity is Zygosity.POSSIBLE_HET:
                chance = (entry.probability or 0) / 100
                copies = {(gene_id, WILD): chance, (WILD, WILD): 1 - chance}
            else:  # pragma: no cover - the enum has no other member
                continue

            merged: dict[Alleles, float] = defaultdict(float)
            for held, held_chance in distribution.items():
                for added, added_chance in copies.items():
                    combined = _combine(held, added)
                    merged[combined] += held_chance * added_chance
            distribution = dict(merged)
        alleles[key] = distribution
    return alleles


def _combine(held: Alleles, added: Alleles) -> Alleles:
    """Put a second gene onto a locus that may already hold one."""
    present = [allele for allele in (*held, *added) if allele != WILD]
    if not present:
        return (WILD, WILD)
    if len(present) == 1:
        return _ordered(present[0], WILD)
    return _ordered(present[0], present[1])


def _offspring_alleles(
    mother: dict[Alleles, float], father: dict[Alleles, float]
) -> dict[Alleles, float]:
    """Cross one locus: each parent gives one of its two alleles."""
    result: dict[Alleles, float] = defaultdict(float)
    for from_mother, mother_chance in mother.items():
        for from_father, father_chance in father.items():
            share = mother_chance * father_chance * 0.25
            for left in from_mother:
                for right in from_father:
                    result[_ordered(left, right)] += share
    return dict(result)


@dataclass(frozen=True)
class Branch:
    """One visible outcome at a locus, and what it hides."""

    alleles: Alleles
    probability: float
    # For a recessive locus that is not visual: each gene the animal may carry
    # one copy of, with the chance that it does, given that it is not visual.
    hets: tuple[tuple[Gene, float], ...] = ()


def _branches(locus: Locus, distribution: dict[Alleles, float]) -> list[Branch]:
    """Split a locus into what can be seen, folding the hidden into it."""
    if not locus.recessive:
        return [
            Branch(alleles=alleles, probability=chance)
            for alleles, chance in distribution.items()
            if chance > 0
        ]

    visual = {
        alleles: chance
        for alleles, chance in distribution.items()
        if WILD not in alleles and chance > 0
    }
    hidden = {
        alleles: chance
        for alleles, chance in distribution.items()
        if WILD in alleles and chance > 0
    }
    branches = [Branch(alleles=alleles, probability=chance) for alleles, chance in visual.items()]

    not_visual = sum(hidden.values())
    if not_visual <= 0:
        return branches

    # A complex of recessives (Albino and Candy) hides one gene or the other,
    # never both, so each is its own chance and they are not added together.
    carried: dict[int, float] = defaultdict(float)
    for alleles, chance in hidden.items():
        for allele in alleles:
            if allele != WILD:
                carried[allele] += chance
    hets = tuple(
        (locus.genes[gene_id], chance / not_visual)
        for gene_id, chance in sorted(carried.items())
        if gene_id in locus.genes
    )
    branches.append(Branch(alleles=(WILD, WILD), probability=not_visual, hets=hets))
    return branches


def _percent(chance: float) -> int:
    """Turn a chance into the whole percent the hobby quotes.

    Two in three is called 66% poss het by every breeder and every price list,
    never 67%, so the fraction is cut rather than rounded. The nudge keeps a
    half that arrived as 0.49999999 from becoming 49.
    """
    return int(chance * 100 + 1e-9)


def _label(locus: Locus, gene: Gene) -> str | None:
    """Name a gene of a split locus by its line, so the two loci read differently."""
    return f"{gene.name} ({locus.line.name})" if locus.line is not None else None


def _carried_for(locus: Locus, branch: Branch) -> list[CarriedGene]:
    """Turn one branch into the genes an animal of that outcome carries."""
    first, second = branch.alleles
    genes = [locus.genes[allele] for allele in (first, second) if allele != WILD]

    if not genes:
        found: list[CarriedGene] = []
        for gene, chance in branch.hets:
            label = _label(locus, gene)
            if chance >= 1 - 1e-9:
                found.append(CarriedGene(gene=gene, zygosity=Zygosity.HET, label=label))
            elif _percent(chance) > 0:
                found.append(
                    CarriedGene(
                        gene=gene,
                        zygosity=Zygosity.POSSIBLE_HET,
                        probability=_percent(chance),
                        label=label,
                    )
                )
        return found

    if locus.recessive:
        if first != second:
            # Two alleles of one recessive complex: a visual compound, written
            # as a het of each, which is how a keeper records a Candino too.
            return [
                CarriedGene(gene=gene, zygosity=Zygosity.HET, label=_label(locus, gene))
                for gene in genes
            ]
        return [CarriedGene(gene=genes[0], zygosity=Zygosity.VISUAL, label=_label(locus, genes[0]))]

    if first == second:
        return [CarriedGene(gene=genes[0], zygosity=Zygosity.SUPER)]
    return [CarriedGene(gene=gene, zygosity=Zygosity.SINGLE) for gene in genes]


def _loci(carried: list[CarriedGene], split: frozenset[int]) -> dict[str, Locus]:
    loci: dict[str, Locus] = {}
    for entry in carried:
        key = _locus_key(entry, split)
        line = entry.line if key != locus_of(entry.gene) else None
        locus = loci.setdefault(key, Locus(key=key, line=line))
        locus.genes[entry.gene.id] = entry.gene
    return loci


class TooManyOutcomesError(Exception):
    """The pairing produces more rows than a keeper can read."""


def polygenic(entry: CarriedGene) -> bool:
    """Whether a carried trait is a line-bred colour or pattern, kept out of a cross."""
    return entry.gene.inheritance is Inheritance.POLYGENIC


def line_bred(mother: list[CarriedGene], father: list[CarriedGene]) -> list[tuple[str, str]]:
    """Return each line-bred trait of the parents and who shows it: dam, sire or both."""
    shown: dict[str, set[str]] = {}
    for who, carried in (("dam", mother), ("sire", father)):
        for entry in carried:
            if polygenic(entry):
                shown.setdefault(entry.gene.name, set()).add(who)
    return [
        (name, "both" if len(who) > 1 else next(iter(who)))
        for name, who in sorted(shown.items(), key=lambda item: item[0].casefold())
    ]


def cross(
    mother: list[CarriedGene],
    father: list[CarriedGene],
    naming: Naming,
    rules: LineRules = NO_RULES,
) -> list[Outcome]:
    """Return what the pairing can produce, most likely first.

    Outcomes that read the same are added together, so one line is one thing a
    keeper will see, and the percentages sum to a hundred. A gene both parents
    carry in lines that are known and not one locus is crossed as two genes,
    one per line: the clutch is double hets, and a table that promised a visual
    would be the most expensive mistake this module can make.
    """
    # A line-bred colour is not one gene and has no square to work out; what
    # the parents show of it is said beside the table, not crossed in it.
    mother = [entry for entry in mother if not polygenic(entry)]
    father = [entry for entry in father if not polygenic(entry)]
    split = split_genes(mother, father, rules)
    loci = _loci([*mother, *father], split)
    mother_alleles = _parent_alleles(mother, split)
    father_alleles = _parent_alleles(father, split)

    per_locus: list[list[Branch]] = []
    keys: list[str] = []
    for key, locus in sorted(loci.items()):
        crossed = _offspring_alleles(
            mother_alleles.get(key, {(WILD, WILD): 1.0}),
            father_alleles.get(key, {(WILD, WILD): 1.0}),
        )
        branches = _branches(locus, crossed)
        if branches:
            per_locus.append(branches)
            keys.append(key)

    if not per_locus:
        return [Outcome(name=compose_morph_name([], naming), probability=1.0, carried=[])]

    total = 1
    for branches in per_locus:
        total *= len(branches)
    if total > MAX_OUTCOMES:
        raise TooManyOutcomesError(total)

    grouped: dict[str, tuple[float, list[CarriedGene]]] = {}
    for combination in product(*per_locus):
        chance = 1.0
        carried: list[CarriedGene] = []
        for key, branch in zip(keys, combination, strict=True):
            chance *= branch.probability
            carried.extend(_carried_for(loci[key], branch))
        if chance <= 0:
            continue
        name = compose_morph_name(carried, naming)
        previous = grouped.get(name)
        if previous is None:
            grouped[name] = (chance, carried)
        else:
            grouped[name] = (previous[0] + chance, previous[1])

    outcomes = [
        Outcome(name=name, probability=chance, carried=carried)
        for name, (chance, carried) in grouped.items()
    ]
    outcomes.sort(key=lambda item: (-item.probability, item.name))
    return outcomes


def cross_animals(
    session: Session,
    mother: list[CarriedGene],
    father: list[CarriedGene],
    rules: LineRules | None = None,
) -> list[Outcome]:
    """Cross two animals, looking the names and the known lines up as it goes."""
    return cross(
        mother, father, load_naming(session), rules if rules is not None else load_rules(session)
    )


__all__ = [
    "MAX_OUTCOMES",
    "Outcome",
    "TooManyOutcomesError",
    "cross",
    "cross_animals",
    "line_bred",
    "polygenic",
]
