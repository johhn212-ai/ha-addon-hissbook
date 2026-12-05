# HissBook

**[Čeština](README.cs.md)**

Home Assistant add-on for keeping records of a reptile collection, breeding projects and feeder colonies.

> **Status:** first public release, 0.1.0. In daily use in the author's collection since autumn 2026; expect rough edges and report them as issues.

## What it does

- **Animals:** species, sex, hatch date, origin, genetics with visual / het / possible het and a readable morph name, a three-generation pedigree, photos and documents.
- **Quick logging from a phone:** feeding (offered the way it was offered last time), refusals, prey left in to confirm in the morning and partly eaten, a whole terrarium or rack fed at once, sheds with the blue phase and where a shed stuck, weights, lengths (snout-vent too), notes; undo within seconds.
- **NFC and QR tags through Home Assistant:** a sticker or a QR code scanned by the companion app on Android or iPhone opens quick actions for that animal or place on the phone that scanned.
- **Health:** cases followed to their end, medication courses with reminders for each dose, quarantines, and the whole record as a PDF for the vet.
- **Housing drawn to scale:** cabinets with their compartments, racks as grids of tubs, a guide that builds a cabinet, a rack or a terrarium from a few measurements, placement checks against the size the species needs.
- **Breeding:** pairings, ovulation, pre-lay shed, clutches, eggs taken out with the reason, clutch photos, incubation countdown with warnings a week and two days ahead, hatchlings created with their parents.
- **Genetics calculator:** expected offspring from your own animals over 217 ball python genes and their allelic complexes, with what breeders and studies report about each genotype (lethal, defects, wobble, fertility) and where it was read. Every gene has a card with its complex, lines, other names and sources, and the animal form finds a gene by any name it is sold under.
- **Feeder colonies:** multimammate mice by litter age, dubia roaches, stored crickets; feeding takes from the stock; a two-week feed plan with shortfalls.
- **Catalogue:** 45 species, small caged mammals among them, with care sheets, climate targets and diets, 81 plants rated per species, substrates; every fact checked against two sources, photos with their licences. The catalogue is a versioned package of its own in [`hissbook/catalogue`](hissbook/catalogue/README.md), so other apps can use it too.
- **Upkeep:** parts with brand, model, power, warranty and spares on the shelf; thorough cleaning on an interval.
- **Reminders:** feeding, weighing, upkeep, hatching, the end of a quarantine, doses due, feeds to confirm, low stock and your own, as Home Assistant notifications.
- **Sales and money:** offers, reservations with deposits, adverts written from the records, a certificate of origin as PDF, income against costs per breeding season.
- **Your data:** nightly backups to a NAS and an export of every table as CSV and JSON.
- **Home Assistant integration:** shows enclosure sensors on the boxes and the overview; publishes its own entities back to Home Assistant.

## Design principles

- Home Assistant measures, controls and alarms. HissBook keeps the records.
- Runs as an add-on with Ingress: login handled by Home Assistant, no open ports.
- SQLite database included in Home Assistant backups, plus nightly copies to a NAS.
- Multilingual from day one: English and Czech, more languages welcome.

## Documentation

- [Add-on documentation](hissbook/DOCS.md)
- [Changelog](hissbook/CHANGELOG.md); the history of the private versions 0.0.x is in [docs/HISTORY.cs.md](docs/HISTORY.cs.md) (Czech)
- [Specification](docs/SPEC.md) and [task list](docs/TASKS.md) (Czech, English translation planned)

## Installation

[![Open your Home Assistant instance and show the add app repository dialog with this repository URL pre-filled.](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fjohhn212-ai%2Fha-addon-herpkeeper)

Or by hand: **Settings → Apps → App store → ⋮ → Repositories** and add
`https://github.com/johhn212-ai/ha-addon-herpkeeper`. Then install **HissBook**, start it and turn on **Show in sidebar**. Runs on **amd64** and **aarch64** (Raspberry Pi 4/5, Home Assistant Green and Yellow). Details in the [documentation](hissbook/DOCS.md#installation).

## Safety

HissBook is a record-keeping tool, not a controller. Heating must be regulated by a hardware thermostat with a thermal cut-off, with Home Assistant only supervising. Nothing in this project is veterinary advice.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Translations are especially welcome.

## License

HissBook is source-available under the [Functional Source License 1.1, ALv2 Future License](LICENSE.md) (FSL-1.1-ALv2). You may use, change and share it for anything except offering a competing commercial product or service, e.g. hosting HissBook for others for money. Running it at home, in your own breeding business, for research or teaching is fine. Two years after each version is published, that version also becomes available under the Apache License 2.0.

The species catalogue in [`hissbook/catalogue`](hissbook/catalogue/README.md) stays under the [Apache License 2.0](hissbook/catalogue/LICENSE); its photographs keep their own licences.

The name HissBook and the logo are not covered by either licence. Versions up to 0.2.0 were released under the Apache License 2.0.
