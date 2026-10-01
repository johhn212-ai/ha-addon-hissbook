# HerpKeeper catalogue

What is known about the animals people keep at home, the food they are given and what they live on. The catalogue is kept apart from the HerpKeeper add-on and has its own version, so any app can use it: the add-on, a web app or a phone app.

- **Species** that people keep: snakes, lizards, turtles and tortoises, amphibians and invertebrates. Each has a care sheet in Czech and English, target warmth and humidity, floor space by size, a menu by food group, substrates and supplements, its legal listing and the sources behind every figure.
- **Genes, named combinations and lines of a gene** for the morphs of the species that have them: which strains of Desert Ghost are one locus, and how firmly the hobby backs it.
- **Feeder animals** with their sizes, how they are kept, bred and gut-loaded, and what 100 g of them holds.
- **Plants**, each rated for the species that eat them.
- **Substrates and substrate mixes** with the share of every component and the depth of the layer.
- **Supplement cards**: a tub of calcium, a D3 powder or a cuttlebone as it is bought.
- **Pictures**: photographs and drawings, with their authors and licences.

Every husbandry figure rests on at least two independent sources. A shop counts as one weak voice, and two pages from the same publisher count as one. A legal listing rests on one primary source or official database, such as EUR-Lex or Species+. A figure no one could check twice is left empty rather than guessed.

## Layout

```
catalogue.yaml     manifest: name, version, format, licence, languages, data files, asset folders
data/*.yaml        the data, one file per kind, in the order a reader applies them
assets/<kind>/     pictures named by the data; each folder credits its authors in ATTRIBUTION.md
                   (the drawings describe themselves in README.md)
CHANGELOG.md       what changed between versions, in Czech and English
```

Texts that a keeper reads are given in both languages as `{"cs": …, "en": …}`. Codes (`python_regius`, `soil_sand`, `calcium`) never change once shipped, because apps find rows by them.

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

- `catalogue.json`: the manifest and every data file already parsed, as `{"manifest": {…}, "data": {"species": […], …}}`;
- the YAML files, the pictures, this README and the changelog.

The zip is reproducible: the same catalogue always gives the same bytes.

## Licence

The data and the drawings are under the Apache License 2.0, like the rest of the repository. Each photograph keeps its own licence (CC0, CC BY or CC BY-SA), listed with its author in the `ATTRIBUTION.md` of its folder. Use it as that licence asks.
