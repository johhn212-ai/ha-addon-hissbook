# HerpKeeper

**[Čeština](README.cs.md)**

Home Assistant add-on for keeping records of a reptile collection, breeding projects and feeder colonies.

> **Status:** in active development and in daily use in a private installation. It becomes installable for everyone after the audit in the publication phase (see [task list](docs/TASKS.md), phase P).

## What it does

- **Animals:** species, sex, hatch date, origin, genetics with visual / het / possible het and a readable morph name, a three-generation pedigree, photos and documents.
- **Quick logging from a phone:** feeding (offered the way it was offered last time), refusals, sheds, weights, lengths, notes; undo within seconds; QR labels on enclosures.
- **Housing drawn to scale:** cabinets with their compartments, racks as grids of tubs, a guide that builds a cabinet, a rack or a terrarium from a few measurements, placement checks against the size the species needs.
- **Breeding:** pairings, ovulation, pre-lay shed, clutches, incubation countdown, hatchlings created with their parents.
- **Genetics calculator:** expected offspring from your own animals over 217 ball python genes and their allelic complexes, with what breeders and studies report about each genotype (lethal, defects, wobble, fertility) and where it was read. Every gene has a card with its complex, lines, other names and sources, and the animal form finds a gene by any name it is sold under.
- **Feeder colonies:** multimammate mice by litter age, dubia roaches, stored crickets; feeding takes from the stock; a two-week feed plan with shortfalls.
- **Catalogue:** 45 species, small caged mammals among them, with care sheets, climate targets and diets, 81 plants rated per species, substrates; every fact checked against two sources, photos with their licences. The catalogue is a versioned package of its own in [`herpkeeper/catalogue`](herpkeeper/catalogue/README.md), so other apps can use it too.
- **Reminders:** feeding, weighing, upkeep, hatching, low stock and your own, as Home Assistant notifications.
- **Sales and money:** offers, reservations with deposits, adverts written from the records, a certificate of origin as PDF, income against costs per breeding season.
- **Your data:** nightly backups to a NAS and an export of every table as CSV and JSON.
- **Home Assistant integration:** shows enclosure sensors on the boxes and the overview; publishes its own entities back to Home Assistant.

## Design principles

- Home Assistant measures, controls and alarms. HerpKeeper keeps the records.
- Runs as an add-on with Ingress: login handled by Home Assistant, no open ports.
- SQLite database included in Home Assistant backups, plus nightly copies to a NAS.
- Multilingual from day one: English and Czech, more languages welcome.

## Documentation

- [Add-on documentation](herpkeeper/DOCS.md)
- [Specification](docs/SPEC.md) and [task list](docs/TASKS.md) (Czech, English translation planned)

## Installation

Not open to everyone yet. Once the repository is public: **Settings → Add-ons → Add-on Store → ⋮ → Repositories** and add
`https://github.com/johhn212-ai/ha-addon-herpkeeper`.

## Safety

HerpKeeper is a record-keeping tool, not a controller. Heating must be regulated by a hardware thermostat with a thermal cut-off, with Home Assistant only supervising. Nothing in this project is veterinary advice.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Translations are especially welcome.

## License

[Apache License 2.0](LICENSE)
