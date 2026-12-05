# HissBook catalogue

What is known about the animals people keep at home, the food they are given and what they live on. The catalogue is kept apart from the HissBook add-on and has its own version, so any app can use it: the add-on, a web app or a phone app.

- **Species** that people keep: snakes, lizards, turtles and tortoises, amphibians and invertebrates. Each has a care sheet in Czech and English, target warmth and humidity, floor space by size, a menu by food group, substrates and supplements, its legal listing and the sources behind every figure.
- **Genes, allelic complexes, named combinations and lines of a gene** for the morphs of the species that have them: which genes are alleles of one locus, which strains of Desert Ghost are one locus, and how firmly the hobby backs it.
- **What is reported about genotypes**: lethal, defects, wobble and fertility, each with how firmly it is backed and where it was read.
- **Feeder animals** with their sizes, how they are kept, bred and gut-loaded, and what 100 g of them holds.
- **Plants**, each rated for the species that eat them.
- **Substrates and substrate mixes** with the share of every component and the depth of the layer.
- **Supplement cards**: a tub of calcium, a D3 powder or a cuttlebone as it is bought.
- **Pictures**: photographs and drawings, with their authors and licences.

Every husbandry figure rests on at least two independent sources. The genes of a species are the exception: every gene the hobby sells is listed, because a keeper may own it, and its `sources` say whether one publisher or two stand behind it. A shop counts as one weak voice, and two pages from the same publisher count as one. A legal listing rests on one primary source or official database, such as EUR-Lex or Species+. A figure no one could check twice is left empty rather than guessed.

## Layout

```
catalogue.yaml     manifest: name, version, format, licence, languages, data files, asset folders
data/*.yaml        the data, one file per kind, in the order a reader applies them
assets/<kind>/     pictures named by the data; each folder credits its authors in ATTRIBUTION.md
                   (the drawings describe themselves in README.md)
CHANGELOG.md       what changed between versions, in Czech and English
```

Texts that a keeper reads are given in both languages as `{"cs": …, "en": …}`.

## Keys

Every record has a key, and apps find records by it: not by the name, which may be corrected, and not by the position in a file, which means nothing. The order of the files' records carries no meaning at all.

**The rule: a key is never taken back.** Once published, a key is never changed, never given to another record and never removed. A record that is withdrawn stays in its file with `deprecated: true`, and with `replaced_by: <key>` where another record takes its place. The name and every other field may change freely.

A key is made of segments of lower-case letters and digits in words joined by underscores (`python_regius`, `soil_sand`), at most 48 characters each; a key of several segments joins them with dots, at most 96 characters in all. A record with a `code` of its own is keyed by it. Every other record is keyed by what it joins, which nobody writes down:

| File | Table | Key | Example |
|---|---|---|---|
| `species` | `species` | `code` | `python_regius` |
| `feeder_species` | `feeder_species` | `code` | `mus_musculus` |
| `plants` | `plant` | `code` | `taraxacum_officinale` |
| `substrates` | `substrate` | `code` | `aspen` |
| `substrate_components` | `substrate_component` | `code` | `topsoil` |
| `substrate_mixes` | `substrate_mix` | `code` | `arid_soil_sand` |
| `substrate_mixes`: parts | `substrate_mix_part` | mix . `component` | `arid_soil_sand.topsoil` |
| `supplement_products` | `supplement_product` | `code` | `calcium_plain` |
| `gene_complexes` | `gene_complex` | species . `code` | `python_regius.bel` |
| `genes` | `gene` | species . `code` | `python_regius.desert_ghost` |
| `genes`: aliases | `gene_alias` | species . gene . the alias folded | `python_regius.axanthic_tsk.black_axanthic` |
| `combo_warnings` | `combo_warning` | species . `code` | `python_regius.super_spider` |
| `gene_lines`: lines | `gene_line` | species . gene . `code` | `python_regius.desert_ghost.bell` |
| `gene_lines`: compatible | `gene_line_compatible` | species . gene . both lines in alphabetical order | `python_regius.desert_ghost.bell.enhancer` |
| `named_combos` | `named_combo` | species . both genes in alphabetical order | `python_regius.lesser.mojave` |
| `housing_rules` | `housing_rule` | species . `code` | `python_regius.hatchling` |
| `feeder_items` | `feeder_item` | feeder species . `size_code` | `mus_musculus.pinky` |
| `climate_targets` | `climate_target` | species . `role` . `season` (`year_round` when not given) | `python_regius.temp_warm.year_round` |
| `species_diet` | `species_diet` | species . `group` | `python_regius.rodent` |
| `species_substrate` | `species_substrate` | species . `substrate` | `python_regius.aspen` |
| `species_plant` | `species_plant` | species . `plant` | `testudo_hermanni.taraxacum_officinale` |
| `species_supplement` | `species_supplement` | species . `topic` | `pogona_vitticeps.calcium` |
| `species_bedding` | `species_bedding` | species | `python_regius` |

**Aliases.** A gene lists the other names it is sold under in `aliases`: a plain alias as a string, one that says more as a mapping with a `name` and, where it applies, the `line` of the gene it means (`Bell Line DG` means the Bell line of Desert Ghost), its own `sources` and `deprecated`. An alias is keyed by its gene and its name *folded*: accents, case and anything that is not a letter or a digit left out, the words joined by underscores (`Oh F@#% Yeah` is `oh_f_yeah`). Within a species a live alias is unique whatever its case and is never the name or the abbreviation of a gene, its own included, so it can never mean two genes; the add-on refuses a catalogue in which one could. A withdrawn alias keeps its key and gives up its name. In `catalogue.json` every alias is a mapping with its `key`.

The photo files only add a picture to a species, a plant or a feeder species, and have no keys of their own. Records refer to each other by code (a gene names its complex, a named combination and a reported issue their genes, a line its gene), never by name.

The add-on checks the keys before it loads anything, and refuses a catalogue in which a key is missing, malformed or given twice, a record refers to one that is not there, or `replaced_by` names an unknown key. Each problem names the file and the record.

**Sync identity.** Every row an app stores from the catalogue gets the identity `uuid5(6f1c2a7e-4b8d-5e93-a1f0-3c7d9e2b5a14, "<table>:<key>")`, with the table as named above. It is therefore the same in every install and every app that follows the rule. A row the keeper wrote has no key and a random identity.

## Versions

The version is `MAJOR.MINOR.PATCH` and independent of the add-on's:

- **MAJOR**: a change of format that an older reader cannot follow. `format` in the manifest changes with it, and a reader refuses a format it does not know.
- **MINOR**: new species, cards or fields.
- **PATCH**: corrections to what is already there.

## For other apps

Build the bundle from the add-on folder:

```
python -m app.catalogue_bundle --out dist
```

The result is `dist/herpkeeper-catalogue-<version>.zip`, which holds:

- `catalogue.json`: the manifest and every data file already parsed, as `{"manifest": {…}, "data": {"species": […], …}}`, each record with its `key`;
- the YAML files, the pictures, this README and the changelog.

The zip is reproducible: the same catalogue always gives the same bytes.

With `--previous <the previous bundle>` the build fails, naming the problem, when:

- a key the previous edition published is missing;
- the version went back, or `format` changed without a new MAJOR;
- anything in the bundle changed (data, pictures, this README, the changelog, the way the JSON is written) while the version stayed the one the previous bundle carries;
- the changelog has no section for the version.

A bundle is named by its version, so one name must always mean one file. Every release does this against the bundle of the release before it (`scripts/previous-catalogue-bundle.sh`).

## Licence

The data and the drawings are under the Apache License 2.0 ([LICENSE](LICENSE)); the rest of the repository has its own licence. Each photograph keeps its own licence (CC0, CC BY or CC BY-SA), listed with its author in the `ATTRIBUTION.md` of its folder. Use it as that licence asks.

The genes, complexes, named combinations and reported issues are facts gathered from public references - chiefly Morphpedia by MorphMarket and World of Ball Pythons, with the breeders' lists and papers each record names - and every record links the pages it was read in. No text or picture of those pages is copied.
