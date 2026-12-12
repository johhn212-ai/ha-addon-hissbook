"""The keys of the catalogue: one name per record that never changes.

A row of the catalogue is found by its key, not by its place in a file or its
number in one database. The number is whatever the database gave it on the
day it was inserted, which differs between two installs, and the human name
changes whenever somebody corrects a spelling. The key does neither: once a
record is published its key is never changed and never used again. A record
that is withdrawn stays in its file with ``deprecated: true`` and, where there
is a successor, ``replaced_by: <key>``.

Records that have a ``code`` of their own in the files - a species, a plant, a
substrate, a gene - are keyed by it. Records that only say how two others
relate - a species' verdict on a plant, a size of a feeder animal - are keyed
by the keys of what they join, in the order this module spells out, so nobody
has to write those down and nobody can write them wrong:

    species              python_regius
    gene_complex         python_regius.bel
    gene                 python_regius.desert_ghost
    combo_warning        python_regius.super_spider
    gene_line            python_regius.desert_ghost.bell
    gene_line_compatible python_regius.desert_ghost.bell.enhancer  (lines in order)
    gene_alias           python_regius.axanthic_tsk.black_axanthic (the alias, folded)
    named_combo          python_regius.lesser.mojave               (genes in order)
    species_plant        testudo_hermanni.taraxacum_officinale

A segment is lower-case letters and digits in words joined by underscores, as
every code the catalogue has ever shipped is; a key joins segments with dots.

Every catalogue row also has a sync identity, the ``sync_id`` every table but
the purely local ones carries. For a row of the catalogue it is derived from
the key, ``uuid5(SYNC_NAMESPACE, "<table>:<key>")``, so the same row has the
same identity in every install and every app that follows this rule. A row a
keeper wrote has no key and a random identity.

This module reads nothing from disk. It is given the parsed files and says
what records they hold, under which keys, and what is wrong with them.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

SEGMENT: Final[str] = r"[a-z0-9]+(?:_[a-z0-9]+)*"
CODE_PATTERN: Final[re.Pattern[str]] = re.compile(rf"^{SEGMENT}$")
KEY_PATTERN: Final[re.Pattern[str]] = re.compile(rf"^{SEGMENT}(?:\.{SEGMENT})*$")
MAX_CODE_LENGTH: Final[int] = 48
MAX_KEY_LENGTH: Final[int] = 96
SEPARATOR: Final[str] = "."

# Fixed for good: changing it would give every catalogue row a new identity.
SYNC_NAMESPACE: Final[uuid.UUID] = uuid.UUID("6f1c2a7e-4b8d-5e93-a1f0-3c7d9e2b5a14")
SYNC_ID_LENGTH: Final[int] = 36

# The default season of a climate target the file does not give one for.
YEAR_ROUND: Final[str] = "year_round"

DEPRECATED: Final[str] = "deprecated"
REPLACED_BY: Final[str] = "replaced_by"
ALIASES: Final[str] = "aliases"


def join(*parts: str) -> str:
    """Spell a key from its segments."""
    return SEPARATOR.join(parts)


def ordered(first: str, second: str) -> tuple[str, str]:
    """Return two codes in the order a key names them: alphabetical."""
    return (first, second) if first <= second else (second, first)


def fold(text: str) -> str:
    """Return a name as two spellings of it that mean the same compare.

    Accents, case and anything that is not a letter or a digit make no
    difference: "Black-Axanthic", "black axanthic" and "BLACK  AXANTHIC" all
    fold to "black axanthic". What a keeper types is folded the same way
    before it is compared with a name.
    """
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(re.findall(r"[^\W_]+", plain.casefold()))


def alias_code(name: str) -> str:
    """Return the segment an alias is keyed by: the alias folded, words joined by underscores."""
    return fold(name).replace(" ", "_")


def alias_entries(value: Any) -> list[Any]:  # noqa: ANN401
    """Return the aliases a gene gives, each as the mapping a reader can extend.

    A file writes a plain alias as a string and one that says more - the line
    it names, its sources, that it is withdrawn - as a mapping with a `name`.
    Anything else is returned as it is, for the reader to refuse.
    """
    if not isinstance(value, list):
        return []
    return [{"name": entry} if isinstance(entry, str) else entry for entry in value]


def sync_id_for(table: str, key: str) -> str:
    """Return the sync identity of a catalogue row: the same in every install."""
    return str(uuid.uuid5(SYNC_NAMESPACE, f"{table}:{key}"))


def new_sync_id() -> str:
    """Return a fresh sync identity for a row nobody else has."""
    return str(uuid.uuid4())


def is_key(value: object) -> bool:
    """Whether a value is spelled as a key may be."""
    return (
        isinstance(value, str) and len(value) <= MAX_KEY_LENGTH and bool(KEY_PATTERN.match(value))
    )


@dataclass(frozen=True)
class Record:
    """One keyed record of the catalogue, and where it was read."""

    table: str
    key: str
    file: str
    where: str
    # The mapping in the file the record was read from, so that a reader can
    # see its other fields and the bundle can write the key into it.
    body: Mapping[str, Any] = field(compare=False, repr=False)


@dataclass(frozen=True)
class Link:
    """A record that names another by its key."""

    file: str
    where: str
    table: str
    key: str


@dataclass
class Catalogue:
    """What a set of catalogue files holds, by table and key, and what is wrong with it."""

    records: dict[str, dict[str, Record]] = field(default_factory=dict)
    links: list[Link] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    def keys(self, table: str) -> set[str]:
        """Return every key of one table."""
        return set(self.records.get(table, {}))

    def all_keys(self) -> set[tuple[str, str]]:
        """Return every (table, key) the catalogue holds."""
        return {(table, key) for table, rows in self.records.items() for key in rows}

    def deprecated(self) -> set[tuple[str, str]]:
        """Return every (table, key) of a record that is withdrawn."""
        return {
            (table, key)
            for table, rows in self.records.items()
            for key, record in rows.items()
            if record.body.get(DEPRECATED) is True
        }


class _Reader:
    """Walk the parsed files once, collecting records, links and problems."""

    def __init__(self) -> None:
        self.found = Catalogue()

    def problem(self, file: str, where: str, what: str) -> None:
        self.found.problems.append(f"{file}: {where}: {what}")

    def code(self, file: str, where: str, body: Any, name: str = "code") -> str | None:  # noqa: ANN401
        """Return a code a record gives, or None after saying what is wrong with it."""
        value = body.get(name) if isinstance(body, Mapping) else None
        if value is None:
            self.problem(file, where, f"no {name}")
            return None
        if not isinstance(value, str) or not CODE_PATTERN.match(value):
            self.problem(file, where, f"{name} {value!r} is not a valid key")
            return None
        if len(value) > MAX_CODE_LENGTH:
            self.problem(file, where, f"{name} {value!r} is longer than {MAX_CODE_LENGTH}")
            return None
        return value

    def segment(self, file: str, where: str, value: Any, what: str) -> str | None:  # noqa: ANN401
        """Return a value a derived key is made of, or None after saying what is wrong."""
        if not isinstance(value, str) or not CODE_PATTERN.match(value):
            self.problem(file, where, f"{what} {value!r} is not a valid key")
            return None
        return value

    def record(self, table: str, key: str, file: str, where: str, body: Any) -> None:  # noqa: ANN401
        if len(key) > MAX_KEY_LENGTH:
            self.problem(file, where, f"key {key} is longer than {MAX_KEY_LENGTH}")
            return
        rows = self.found.records.setdefault(table, {})
        if key in rows:
            first = rows[key]
            self.problem(file, where, f"duplicate {table} key {key} (first in {first.file})")
            return
        rows[key] = Record(table, key, file, where, body if isinstance(body, Mapping) else {})

    def link(self, file: str, where: str, table: str, key: str) -> None:
        self.found.links.append(Link(file, where, table, key))

    # The shapes the files come in.

    def listed(self, file: str, rows: Any, table: str) -> list[tuple[str, Mapping[str, Any]]]:  # noqa: ANN401
        """Read a file that is a list of records with codes of their own."""
        found: list[tuple[str, Mapping[str, Any]]] = []
        if rows is None:
            return found
        if not isinstance(rows, list):
            self.problem(file, "top level", "is not a list")
            return found
        for index, body in enumerate(rows):
            where = f"[{index}]"
            if not isinstance(body, Mapping):
                self.problem(file, where, "is not a mapping")
                continue
            code = self.code(file, f"{where} {body.get('code', '')}".strip(), body)
            if code is None:
                continue
            self.record(table, code, file, code, body)
            found.append((code, body))
        return found

    def grouped(self, file: str, data: Any, owner: str) -> list[tuple[str, Any]]:  # noqa: ANN401
        """Read a file that is a mapping from the key of an owner to what it says of it."""
        if data is None:
            return []
        if not isinstance(data, Mapping):
            self.problem(file, "top level", "is not a mapping")
            return []
        found: list[tuple[str, Any]] = []
        for owner_key, content in data.items():
            if not is_key(owner_key):
                self.problem(file, str(owner_key), "is not a valid key")
                continue
            self.link(file, str(owner_key), owner, str(owner_key))
            found.append((str(owner_key), content))
        return found

    def rows(self, file: str, owner_key: str, content: Any) -> list[tuple[int, Mapping[str, Any]]]:  # noqa: ANN401
        if not isinstance(content, list):
            self.problem(file, owner_key, "is not a list")
            return []
        found: list[tuple[int, Mapping[str, Any]]] = []
        for index, body in enumerate(content):
            if not isinstance(body, Mapping):
                self.problem(file, f"{owner_key}[{index}]", "is not a mapping")
                continue
            found.append((index, body))
        return found

    def per_owner(
        self,
        file: str,
        data: Any,  # noqa: ANN401
        owner: str,
        table: str,
        parts: Iterable[tuple[str, str]],
        link: tuple[str, str] | None = None,
        defaults: Mapping[str, str] | None = None,
    ) -> None:
        """Read rows grouped under an owner, keyed by the owner and some of their fields.

        `parts` names the fields that follow the owner's key, each with how a
        problem should call it; `link` names a field that is the code of a
        record of another table, which must exist.
        """
        fields = list(parts)
        for owner_key, content in self.grouped(file, data, owner):
            for index, body in self.rows(file, owner_key, content):
                where = f"{owner_key}[{index}]"
                segments = [owner_key]
                for name, what in fields:
                    raw = body.get(name, (defaults or {}).get(name))
                    value = self.segment(file, where, raw, what)
                    if value is None:
                        break
                    segments.append(value)
                else:
                    key = join(*segments)
                    self.record(table, key, file, key, body)
                    if link is not None:
                        name, target = link
                        self.link(file, key, target, str(body.get(name)))

    def attributes(self, file: str, data: Any, owner: str) -> None:  # noqa: ANN401
        """Read a file that only adds fields to records of another table."""
        self.grouped(file, data, owner)


def _species(reader: _Reader, file: str, data: Any) -> None:  # noqa: ANN401
    reader.listed(file, data, "species")


def _complexes(reader: _Reader, file: str, data: Any) -> None:  # noqa: ANN401
    for species, content in reader.grouped(file, data, "species"):
        for index, body in reader.rows(file, species, content):
            code = reader.code(file, f"{species}[{index}] {body.get('name', '')}".strip(), body)
            if code is not None:
                key = join(species, code)
                reader.record("gene_complex", key, file, key, body)


def _gene_aliases(
    reader: _Reader,
    file: str,
    species: str,
    gene: str,
    body: Mapping[str, Any],
) -> list[tuple[str, str, str, bool]]:
    """Record the aliases of one gene; return each as (folded, name, where, withdrawn)."""
    raw = body.get(ALIASES)
    gene_key = join(species, gene)
    if raw is None:
        return []
    if not isinstance(raw, list):
        reader.problem(file, gene_key, f"{ALIASES} is not a list")
        return []
    found: list[tuple[str, str, str, bool]] = []
    for index, entry in enumerate(raw):
        where = f"{gene_key}.{ALIASES}[{index}]"
        mapping = {"name": entry} if isinstance(entry, str) else entry
        name = mapping.get("name") if isinstance(mapping, Mapping) else None
        if not isinstance(name, str) or not fold(name):
            reader.problem(file, where, "an alias needs a name")
            continue
        code = alias_code(name)
        if not CODE_PATTERN.match(code):
            reader.problem(file, where, f"alias {name!r} does not fold to a valid key ({code!r})")
            continue
        if len(code) > MAX_CODE_LENGTH:
            reader.problem(file, where, f"alias {name!r} is longer than {MAX_CODE_LENGTH}")
            continue
        key = join(gene_key, code)
        reader.record("gene_alias", key, file, key, mapping)
        line = mapping.get("line")
        if line is not None:
            checked = reader.segment(file, key, line, "line")
            if checked is not None:
                reader.link(file, key, "gene_line", join(gene_key, checked))
        found.append((fold(name), name, key, mapping.get(DEPRECATED) is True))
    return found


def _check_aliases(
    reader: _Reader,
    file: str,
    names: Mapping[str, str],
    aliases: list[tuple[str, tuple[str, str, str, bool]]],
) -> None:
    """Refuse an alias that could mean two genes.

    An alias is unique within its species whatever its case, and may not be
    the name or the abbreviation of a gene - another gene's, which would make
    it mean two, nor its own, which says nothing. A withdrawn alias gives up
    its name, so a later edition may give it to another gene.
    """
    live: dict[str, str] = {}
    for gene, (folded, name, where, withdrawn) in aliases:
        owner = names.get(folded)
        if owner == gene:
            reader.problem(file, where, f"alias {name!r} repeats the gene's own name")
            continue
        if owner is not None:
            reader.problem(file, where, f"alias {name!r} is the name of the gene {owner}")
            continue
        if withdrawn:
            continue
        other = live.setdefault(folded, gene)
        if other != gene:
            reader.problem(file, where, f"alias {name!r} names two genes: {other} and {gene}")


def _genes(reader: _Reader, file: str, data: Any) -> None:  # noqa: ANN401
    for species, content in reader.grouped(file, data, "species"):
        names: dict[str, str] = {}
        aliases: list[tuple[str, tuple[str, str, str, bool]]] = []
        for index, body in reader.rows(file, species, content):
            code = reader.code(file, f"{species}[{index}] {body.get('name', '')}".strip(), body)
            if code is None:
                continue
            key = join(species, code)
            reader.record("gene", key, file, key, body)
            if body.get("complex") is not None:
                complex_code = reader.segment(file, key, body.get("complex"), "complex")
                if complex_code is not None:
                    reader.link(file, key, "gene_complex", join(species, complex_code))
            for field_name in ("name", "abbrev"):
                value = body.get(field_name)
                if isinstance(value, str) and fold(value):
                    names.setdefault(fold(value), code)
            aliases.extend(
                (code, alias) for alias in _gene_aliases(reader, file, species, code, body)
            )
        _check_aliases(reader, file, names, aliases)


def _warnings(reader: _Reader, file: str, data: Any) -> None:  # noqa: ANN401
    for species, content in reader.grouped(file, data, "species"):
        for index, body in reader.rows(file, species, content):
            code = reader.code(file, f"{species}[{index}]", body)
            if code is None:
                continue
            key = join(species, code)
            genes = body.get("genes")
            if not isinstance(genes, list) or not 1 <= len(genes) <= 2:
                reader.problem(file, key, "must name one or two genes")
                continue
            reader.record("combo_warning", key, file, key, body)
            for part in genes:
                gene = part.get("gene") if isinstance(part, Mapping) else None
                checked = reader.segment(file, key, gene, "gene")
                if checked is not None:
                    reader.link(file, key, "gene", join(species, checked))


def _named_combos(reader: _Reader, file: str, data: Any) -> None:  # noqa: ANN401
    for species, content in reader.grouped(file, data, "species"):
        for index, body in reader.rows(file, species, content):
            where = f"{species}[{index}] {body.get('name', '')}".strip()
            genes = body.get("genes")
            if not isinstance(genes, list) or len(genes) != 2:
                reader.problem(file, where, "does not name two genes")
                continue
            codes = [reader.segment(file, where, gene, "gene") for gene in genes]
            if None in codes:
                continue
            first, second = ordered(str(codes[0]), str(codes[1]))
            key = join(species, first, second)
            reader.record("named_combo", key, file, key, body)
            for code in {first, second}:
                reader.link(file, key, "gene", join(species, code))


def _gene_lines(reader: _Reader, file: str, data: Any) -> None:  # noqa: ANN401
    for species, content in reader.grouped(file, data, "species"):
        if not isinstance(content, Mapping):
            reader.problem(file, species, "is not a mapping of lines and compatible pairs")
            continue
        for index, body in reader.rows(file, f"{species}.lines", content.get("lines") or []):
            where = f"{species}.lines[{index}]"
            gene = reader.segment(file, where, body.get("gene"), "gene")
            code = reader.code(file, where, body)
            if gene is None or code is None:
                continue
            key = join(species, gene, code)
            reader.record("gene_line", key, file, key, body)
            reader.link(file, key, "gene", join(species, gene))
        for index, body in reader.rows(
            file, f"{species}.compatible", content.get("compatible") or []
        ):
            where = f"{species}.compatible[{index}]"
            gene = reader.segment(file, where, body.get("gene"), "gene")
            lines = body.get("lines")
            if gene is None:
                continue
            if not isinstance(lines, list) or len(lines) != 2 or lines[0] == lines[1]:
                reader.problem(file, where, "a compatible pair must name two different lines")
                continue
            codes = [reader.segment(file, where, line, "line") for line in lines]
            if None in codes:
                continue
            first, second = ordered(str(codes[0]), str(codes[1]))
            key = join(species, gene, first, second)
            reader.record("gene_line_compatible", key, file, key, body)
            for code in (first, second):
                reader.link(file, key, "gene_line", join(species, gene, code))


def _mixes(reader: _Reader, file: str, data: Any) -> None:  # noqa: ANN401
    for code, body in reader.listed(file, data, "substrate_mix"):
        parts = body.get("parts")
        if not isinstance(parts, list):
            continue
        for index, part in enumerate(parts):
            where = f"{code}.parts[{index}]"
            if not isinstance(part, Mapping):
                reader.problem(file, where, "is not a mapping")
                continue
            component = reader.segment(file, where, part.get("component"), "component")
            if component is None:
                continue
            key = join(code, component)
            reader.record("substrate_mix_part", key, file, key, part)
            reader.link(file, key, "substrate_component", component)


def _bedding(reader: _Reader, file: str, data: Any) -> None:  # noqa: ANN401
    for species, body in reader.grouped(file, data, "species"):
        if not isinstance(body, Mapping):
            reader.problem(file, species, "is not a mapping")
            continue
        reader.record("species_bedding", species, file, species, body)
        if body.get("mix") is not None:
            reader.link(file, species, "substrate_mix", str(body["mix"]))


def _read_file(reader: _Reader, name: str, data: Any) -> None:  # noqa: ANN401
    """Read one file by the shape its name says it has."""
    match name:
        case "species.yaml":
            _species(reader, name, data)
        case "gene_complexes.yaml":
            _complexes(reader, name, data)
        case "genes.yaml":
            _genes(reader, name, data)
        case "named_combos.yaml":
            _named_combos(reader, name, data)
        case "combo_warnings.yaml":
            _warnings(reader, name, data)
        case "gene_lines.yaml":
            _gene_lines(reader, name, data)
        case "housing_rules.yaml":
            reader.per_owner(name, data, "species", "housing_rule", [("code", "code")])
        case "feeder_species.yaml":
            reader.listed(name, data, "feeder_species")
        case "feeder_items.yaml":
            reader.per_owner(name, data, "feeder_species", "feeder_item", [("size_code", "size")])
        case "climate_targets.yaml":
            reader.per_owner(
                name,
                data,
                "species",
                "climate_target",
                [("role", "role"), ("season", "season")],
                defaults={"season": YEAR_ROUND},
            )
        case "species_diet.yaml":
            reader.per_owner(name, data, "species", "species_diet", [("group", "food group")])
        case "substrates.yaml":
            reader.listed(name, data, "substrate")
        case "substrate_components.yaml":
            reader.listed(name, data, "substrate_component")
        case "substrate_mixes.yaml":
            _mixes(reader, name, data)
        case "species_bedding.yaml":
            _bedding(reader, name, data)
        case "supplement_products.yaml":
            reader.listed(name, data, "supplement_product")
        case "species_substrate.yaml":
            reader.per_owner(
                name,
                data,
                "species",
                "species_substrate",
                [("substrate", "substrate")],
                link=("substrate", "substrate"),
            )
        case "plants.yaml":
            reader.listed(name, data, "plant")
        case "species_plant.yaml":
            reader.per_owner(
                name,
                data,
                "species",
                "species_plant",
                [("plant", "plant")],
                link=("plant", "plant"),
            )
        case "species_supplement.yaml":
            reader.per_owner(name, data, "species", "species_supplement", [("topic", "topic")])
        case "species_photos.yaml":
            reader.attributes(name, data, "species")
        case "plant_photos.yaml":
            reader.attributes(name, data, "plant")
        case "feeder_photos.yaml":
            reader.attributes(name, data, "feeder_species")
        case "growth_references.yaml":
            reader.per_owner(name, data, "species", "growth_curve", [("measure", "measure")])
        case _:
            reader.problem(name, "file", "is not a file of the catalogue this add-on knows")


def _check_withdrawals(reader: _Reader) -> None:
    for table, rows in reader.found.records.items():
        for key, record in rows.items():
            deprecated = record.body.get(DEPRECATED)
            successor = record.body.get(REPLACED_BY)
            if deprecated is not None and not isinstance(deprecated, bool):
                reader.problem(record.file, key, f"{DEPRECATED} is not true or false")
            if successor is None:
                continue
            if deprecated is not True:
                reader.problem(
                    record.file, key, f"{REPLACED_BY} on a record that is not deprecated"
                )
            elif successor == key:
                reader.problem(record.file, key, f"{REPLACED_BY} names the record itself")
            elif not is_key(successor) or successor not in rows:
                reader.problem(
                    record.file, key, f"{REPLACED_BY} names an unknown {table} {successor}"
                )


def read(data: Mapping[str, Any]) -> Catalogue:
    """Read the parsed files of a catalogue, given by file name; a missing one is skipped."""
    reader = _Reader()
    for name, content in data.items():
        _read_file(reader, name, content)
    seen: set[Link] = set()
    unique: list[Link] = []
    for link in reader.found.links:
        if link not in seen:
            seen.add(link)
            unique.append(link)
    reader.found.links = unique
    known = reader.found.records
    for link in reader.found.links:
        if link.key not in known.get(link.table, {}):
            reader.problem(link.file, link.where, f"names an unknown {link.table} {link.key}")
    _check_withdrawals(reader)
    return reader.found


# How many problems of a broken catalogue an error names; the rest are counted.
SHOWN_PROBLEMS: Final[int] = 20


def summary(found: list[str]) -> str:
    """Say what is wrong with a catalogue in one message, naming the first few problems."""
    shown = "\n".join(found[:SHOWN_PROBLEMS])
    hidden = len(found) - SHOWN_PROBLEMS
    more = f"\n... and {hidden} more" if hidden > 0 else ""
    return f"The catalogue has {len(found)} problems with its keys:\n{shown}{more}"


def problems(data: Mapping[str, Any]) -> list[str]:
    """Return what is wrong with the keys of a catalogue, empty when nothing is."""
    return read(data).problems


def vanished(previous: Catalogue, current: Catalogue) -> list[str]:
    """Return the keys an earlier edition published that a later one dropped.

    A key is never taken back: a record that is withdrawn stays, deprecated.
    """
    return sorted(f"{table} {key}" for table, key in previous.all_keys() - current.all_keys())


def with_keys(data: Mapping[str, Any]) -> None:
    """Write each record's key into the record itself, for readers that cannot derive it.

    A plain alias, written as a string, becomes a mapping with its name first,
    so that it has somewhere to carry its key.
    """
    genes = data.get("genes.yaml")
    if isinstance(genes, Mapping):
        for rows in genes.values():
            for body in rows if isinstance(rows, list) else []:
                if isinstance(body, dict) and isinstance(body.get(ALIASES), list):
                    body[ALIASES] = alias_entries(body[ALIASES])
    for rows in read(data).records.values():
        for record in rows.values():
            body = record.body
            if isinstance(body, dict):
                body["key"] = record.key


__all__ = [
    "ALIASES",
    "CODE_PATTERN",
    "DEPRECATED",
    "KEY_PATTERN",
    "MAX_CODE_LENGTH",
    "MAX_KEY_LENGTH",
    "REPLACED_BY",
    "SYNC_ID_LENGTH",
    "SYNC_NAMESPACE",
    "Catalogue",
    "Link",
    "Record",
    "alias_code",
    "alias_entries",
    "fold",
    "is_key",
    "join",
    "new_sync_id",
    "ordered",
    "problems",
    "read",
    "summary",
    "sync_id_for",
    "vanished",
    "with_keys",
]
