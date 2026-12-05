# Changelog

## 0.1.1

- **Back up now** on the *Your data* page: copies the database to the backup folder on the share at once, as the nightly backup does, and shows when the last backup ran.
- Groundwork for the new name: a fresh install with an empty database takes over the newest sound database from `/share/hissbook/restore` or from the old backup folder `/share/herpkeeper/backup`. An existing database is never replaced, and the source file is only read.

## 0.1.0

First public release. HerpKeeper was developed and used daily in a private
installation through versions 0.0.1–0.0.115; that history is kept, in Czech,
in [`docs/HISTORY.cs.md`](https://github.com/johhn212-ai/ha-addon-herpkeeper/blob/main/docs/HISTORY.cs.md).

**What is in it**

- **Animals:** species, sex, hatch and arrival date, origin, genetics (visual / het / possible het) with a readable morph name, a three-generation pedigree, photos and papers.
- **Quick log from a phone:** feeds (offered, refused, partly eaten, left in overnight and confirmed in the morning), feeds in parts of the day (greens in the morning, insects in the evening), a whole terrarium or rack fed at once, sheds with the blue phase, weights, lengths (total and snout-vent), notes; back-dated entries; undo.
- **History of an animal:** feeding day by day with totals per food, weight and length charts with every measurement, sheds.
- **Health:** cases followed to their end, medication courses with dose reminders, quarantines, the animal's record as a PDF.
- **Housing:** cabinets, racks and terrariums drawn to scale, a guide that builds them from a few measurements, placement checks against what the species needs, Home Assistant sensors shown on each place with day and night targets.
- **Breeding:** pairings, ovulation and pre-lay shed, clutches, incubation countdown, hatchlings created with their parents, a genetics calculator over 217 ball python genes.
- **Feeder colonies:** rodents by litter, roaches and crickets (bought by the litre), chores, a two-week feed plan, sales with a price list.
- **Catalogue 3.5.0:** 45 species with care sheets, climate targets and diets, 85 plants rated per species, substrates and mixes; every fact from two sources, photos with their licences.
- **Plans, papers, money:** a wishlist with offers, certificates of origin, costs and income per season, your own name and logo on documents and labels.
- **Home Assistant:** Ingress panel for every user, notifications, NFC and QR tags through the companion app, entities published over MQTT, nightly backups to a share and a full export.

**New in this release**

- The add-on is built for **amd64 and aarch64** (Raspberry Pi, Home Assistant Green and Yellow).
- Icon and logo for the add-on store.
- **Your own currency:** the default is EUR, set yours under the add-on options. Plans and offers take prices in your currency or in EUR, USD, GBP, CZK or PLN, summed apart and never converted (migration 0036). An installation that already has CZK set keeps it.
- A **Back** button in the top bar on every page below the tab bar.
- English changelog from this version on.

Upgrading from a private 0.0.x installation keeps every record: no migration beyond those already in 0.0.115.
