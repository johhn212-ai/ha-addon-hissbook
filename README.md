# HerpKeeper

**[Čeština](README.cs.md)**

Home Assistant add-on for keeping records of a reptile collection, breeding projects and feeder colonies.

> **Status:** early development, not installable yet. The first usable version (MVP) is planned for the end of November 2026.

## What it does

- **Animals:** ball pythons, bearded dragons, tortoises and more; genetics with visual / het / possible het, photos and documents.
- **Quick logging from a phone:** feeding, refusals, sheds, weights, notes; QR labels on enclosures.
- **Breeding:** pairings, ovulation, pre-lay shed, clutches, incubation countdown, hatchlings created with parents.
- **Feeder colonies:** multimammate mice (Mastomys) by litter age, dubia roaches, stored crickets; feeding reduces stock automatically.
- **Genetics calculator** (planned): expected offspring from your own animals, with wobble and complex warnings.
- **Home Assistant integration:** shows enclosure sensors, sends reminders via notify, publishes stock and feeding entities back to Home Assistant.

## Design principles

- Home Assistant measures, controls and alarms. HerpKeeper keeps the records.
- Runs as an add-on with Ingress: login handled by Home Assistant, no open ports.
- SQLite database included in Home Assistant backups, plus nightly copies to a NAS.
- Multilingual from day one: English and Czech, more languages welcome.

## Documentation

- [Add-on documentation](herpkeeper/DOCS.md)
- [Specification](docs/SPEC.md) and [task list](docs/TASKS.md) (Czech, English translation planned)

## Installation

Not available yet. Once the first release is out: **Settings → Add-ons → Add-on Store → ⋮ → Repositories** and add
`https://github.com/johhn212-ai/ha-addon-herpkeeper`.

## Safety

HerpKeeper is a record-keeping tool, not a controller. Heating must be regulated by a hardware thermostat with a thermal cut-off, with Home Assistant only supervising. Nothing in this project is veterinary advice.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Translations are especially welcome.

## License

[Apache License 2.0](LICENSE)
