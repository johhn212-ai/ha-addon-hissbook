"""What the hobby reports about a genotype, matched against an animal or an outcome.

The catalogue ships what breeders and studies report: Super Spider not
hatching, Spider with Champagne, the duckbill of a Super Cinnamon, the
infertility of Desert females. Nothing here removes an outcome from a cross or
refuses a pairing. A keeper is told what is reported, how firmly and where it
was read, and the decision stays theirs: a lethal flag that silently dropped a
quarter of a clutch would hide the one thing worth knowing.

An issue names one gene or two, each with the copies it needs. A copy is
counted only where it is certain - a possible het is not a copy - and a gene
the calculator split into its lines is counted per line, so two hets of two
lines of Desert Ghost are not one visual.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import Confidence, GenotypeIssue, Inheritance, IssueZygosity, Sex, Zygosity
from app.i18n import N_, gettext, local_text
from app.models import ComboWarning
from app.morphs import CarriedGene

# The order issues are shown in: what costs a clutch first.
SEVERITY: Final[dict[GenotypeIssue, int]] = {
    GenotypeIssue.LETHAL: 0,
    GenotypeIssue.DEFECT: 1,
    GenotypeIssue.WOBBLE: 2,
    GenotypeIssue.FERTILITY: 3,
    GenotypeIssue.NOTE: 4,
}

_KIND: Final[dict[GenotypeIssue, str]] = {
    GenotypeIssue.LETHAL: N_("Reported lethal"),
    GenotypeIssue.DEFECT: N_("Defect"),
    GenotypeIssue.WOBBLE: N_("Wobble"),
    GenotypeIssue.FERTILITY: N_("Fertility"),
    GenotypeIssue.NOTE: N_("Note"),
}
_CONFIDENCE: Final[dict[Confidence, str]] = {
    Confidence.HIGH: N_("well backed"),
    Confidence.MEDIUM: N_("reported by breeders"),
    Confidence.LOW: N_("a single report"),
}
_SEX: Final[dict[Sex, str]] = {
    Sex.FEMALE: N_("Females only"),
    Sex.MALE: N_("Males only"),
}


def issue_kind_label(kind: GenotypeIssue | str) -> str:
    """Return the translated name of a kind of reported issue."""
    return gettext(_KIND[GenotypeIssue(kind)])


def issue_confidence_label(confidence: Confidence | str) -> str:
    """Return how firmly a reported issue is backed, in words."""
    return gettext(_CONFIDENCE[Confidence(confidence)])


def issue_sex_label(sex: Sex | str | None) -> str:
    """Return which sex an issue concerns, or nothing when it concerns both."""
    if sex is None:
        return ""
    found = _SEX.get(Sex(sex))
    return gettext(found) if found else ""


@dataclass(frozen=True)
class Issue:
    """One reported issue, ready to be shown."""

    key: str
    kind: GenotypeIssue
    confidence: Confidence
    text: str
    sex: Sex | None
    sources: tuple[tuple[str, str], ...]

    @property
    def rank(self) -> tuple[int, str]:
        """Where it stands in a list: the most serious first."""
        return (SEVERITY[self.kind], self.key)


@dataclass(frozen=True)
class Rules:
    """Every reported issue of the catalogue and the keeper's own, read once."""

    warnings: tuple[ComboWarning, ...] = ()
    by_gene: dict[int, tuple[ComboWarning, ...]] = field(default_factory=dict)

    @classmethod
    def of(cls, warnings: Iterable[ComboWarning]) -> Rules:
        """Index the issues by the first gene they name."""
        found = tuple(warnings)
        index: dict[int, list[ComboWarning]] = defaultdict(list)
        for warning in found:
            index[warning.gene_a_id].append(warning)
        return cls(warnings=found, by_gene={gene: tuple(rows) for gene, rows in index.items()})


NO_ISSUES: Final[Rules] = Rules()


def load_issues(session: Session) -> Rules:
    """Read every reported issue."""
    return Rules.of(session.scalars(select(ComboWarning).order_by(ComboWarning.id)))


def _copies(carried: Sequence[CarriedGene]) -> dict[int, int]:
    """Return how many certain copies of each gene a genotype holds.

    A gene split into its lines holds its copies per line; the most any one
    line holds is what the gene holds, since two lines are two loci.
    """
    per_line: dict[tuple[int, str | None], int] = defaultdict(int)
    for entry in carried:
        if entry.zygosity is Zygosity.POSSIBLE_HET:
            continue
        copies = 2 if entry.zygosity in {Zygosity.SUPER, Zygosity.VISUAL} else 1
        per_line[(entry.gene.id, entry.label)] += copies
    found: dict[int, int] = {}
    for (gene_id, _), copies in per_line.items():
        found[gene_id] = max(found.get(gene_id, 0), copies)
    return found


def _holds(copies: int, zygosity: IssueZygosity, recessive: bool) -> bool:
    """Whether a number of copies of a gene is what an issue asks for."""
    if recessive:
        # A recessive shows only in two copies, whatever the issue calls it.
        return copies >= 2 and zygosity in {IssueZygosity.VISUAL, IssueZygosity.ANY}
    if zygosity is IssueZygosity.SINGLE:
        return copies == 1
    if zygosity is IssueZygosity.SUPER:
        return copies >= 2
    if zygosity is IssueZygosity.ANY:
        return copies >= 1
    return False


def _compound_visual(carried: Sequence[CarriedGene], gene_id: int) -> bool:
    """Whether a recessive gene shows as one of two alleles of its complex (a Candino)."""
    hets = [
        entry
        for entry in carried
        if entry.zygosity is Zygosity.HET and entry.gene.inheritance is Inheritance.RECESSIVE
    ]
    mine = next((entry for entry in hets if entry.gene.id == gene_id), None)
    if mine is None or mine.gene.complex_id is None:
        return False
    return any(
        entry.gene.id != gene_id and entry.gene.complex_id == mine.gene.complex_id for entry in hets
    )


def _gene_matches(
    carried: Sequence[CarriedGene],
    copies: dict[int, int],
    gene_id: int,
    zygosity: IssueZygosity,
) -> bool:
    entry = next((item for item in carried if item.gene.id == gene_id), None)
    if entry is None:
        return False
    recessive = entry.gene.inheritance is Inheritance.RECESSIVE
    held = copies.get(gene_id, 0)
    if recessive and held < 2 and _compound_visual(carried, gene_id):
        held = 2
    return _holds(held, zygosity, recessive)


def _matches(
    warning: ComboWarning, carried: Sequence[CarriedGene], copies: dict[int, int], sex: Sex | None
) -> bool:
    if warning.sex is not None and sex in {Sex.MALE, Sex.FEMALE} and warning.sex is not sex:
        return False
    if not _gene_matches(carried, copies, warning.gene_a_id, warning.zygosity_a):
        return False
    if warning.gene_b_id is None or warning.zygosity_b is None:
        return True
    return _gene_matches(carried, copies, warning.gene_b_id, warning.zygosity_b)


def _issue(warning: ComboWarning) -> Issue:
    sources = tuple(
        (str(source.get("title", "")), str(source.get("url", "")))
        for source in warning.sources or []
        if isinstance(source, dict) and source.get("url")
    )
    return Issue(
        key=warning.catalog_key or f"own:{warning.id}",
        kind=GenotypeIssue(warning.kind),
        confidence=Confidence(warning.confidence),
        text=local_text(warning.text_i18n),
        sex=warning.sex,
        sources=sources,
    )


def issues_for(carried: Sequence[CarriedGene], rules: Rules, sex: Sex | None = None) -> list[Issue]:
    """Return what is reported about a genotype, the most serious first.

    `sex` is the animal's, where it is known: an issue that concerns only the
    other sex is left out. For the outcome of a cross the sex is not known, and
    such an issue is kept with the sex it concerns.
    """
    if not carried or not rules.warnings:
        return []
    copies = _copies(carried)
    present = {entry.gene.id for entry in carried}
    found: dict[str, Issue] = {}
    for gene_id in present:
        for warning in rules.by_gene.get(gene_id, ()):
            if _matches(warning, carried, copies, sex):
                issue = _issue(warning)
                found[issue.key] = issue
    return sorted(found.values(), key=lambda item: item.rank)


def by_kind(issues: Sequence[Issue]) -> list[tuple[GenotypeIssue, str]]:
    """Fold issues into one mark per kind, the most serious first, their texts joined.

    An outcome of a Spider by a Champagne is reported for two kinds of wobble;
    the table row says "wobble" once and keeps both texts for the tooltip.
    """
    texts: dict[GenotypeIssue, list[str]] = {}
    for issue in sorted(issues, key=lambda item: item.rank):
        texts.setdefault(issue.kind, []).append(issue.text)
    return [(kind, " ".join(found)) for kind, found in texts.items()]


@dataclass(frozen=True)
class IssueShare:
    """One reported issue across a clutch: how much of it the issue concerns."""

    issue: Issue
    probability: float

    @property
    def percent(self) -> float:
        """The share as a percentage."""
        return self.probability * 100


def clutch_issues(outcomes: Iterable[tuple[float, Sequence[Issue]]]) -> list[IssueShare]:
    """Add up, per issue, the share of a clutch whose outcomes it is reported for."""
    shares: dict[str, float] = defaultdict(float)
    issues: dict[str, Issue] = {}
    for probability, found in outcomes:
        for issue in found:
            shares[issue.key] += probability
            issues[issue.key] = issue
    return sorted(
        (IssueShare(issue=issues[key], probability=share) for key, share in shares.items()),
        key=lambda item: item.issue.rank,
    )


def parent_issues(
    mother: Sequence[CarriedGene], father: Sequence[CarriedGene], rules: Rules
) -> list[tuple[Sex, Issue]]:
    """Return what is reported about the parents' fertility, each with whose it is.

    A female Desert is the case this exists for: she is the one reported not
    to breed, and a keeper deserves to hear it before the season, not after.
    """
    found: list[tuple[Sex, Issue]] = []
    for sex, carried in ((Sex.FEMALE, mother), (Sex.MALE, father)):
        found.extend(
            (sex, issue)
            for issue in issues_for(carried, rules, sex)
            if issue.kind is GenotypeIssue.FERTILITY
        )
    return found


__all__ = [
    "NO_ISSUES",
    "Issue",
    "IssueShare",
    "Rules",
    "by_kind",
    "clutch_issues",
    "issue_confidence_label",
    "issue_kind_label",
    "issue_sex_label",
    "issues_for",
    "load_issues",
    "parent_issues",
]
