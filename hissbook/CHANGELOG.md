# Changelog

## 0.8.0

- **Say it instead of typing it.** HissBook takes records and questions from Home Assistant, so a voice assistant can write a feeding, a weight, a length, a shed, a stool, fresh water, a cleaning or a note, and say when somebody last ate, what it weighs and who is due today. Names are understood the way they are spoken, with Czech endings and without accents; "the dragons" means all of them.
- **Nothing heard is written straight away.** A record is checked and read back first - the animal, the food, the figure, the last weighing beside the new one - and written only after a yes. A weight far from the last one is flagged. The last record can be taken back for ten minutes.
- A feed without a named food is the animal's usual one at this part of the day, and it comes off the stock as from the form. A feed left in the box overnight is settled by saying how it turned out.
- It works through two events, `hissbook_request` and `hissbook_response`, which any script or automation can use; the documentation (*Voice and scripts*) has them with an example. The option `ha_requests` turns it off.

## 0.7.0

- **A scanned label says what was fed.** The page a label opens has the whole feed form now: the kind of food, the item from your stock, how many and how it was offered, starting at the last feed. For a bearded dragon or a tortoise there is the salad too. Every tap comes back to the same page with *Undo*, so feeding, water and cleaning are three taps in a row.
- **Water and cleaning.** New one-tap records: *Fresh water*, *Mess picked out* and *Cleaned all through*. They belong to the place, so animals sharing a terrarium share them. They are on the scanned label, on the animal's card and on the place's page, each with when it was last done. *Cleaned all through* also starts the countdown of the place's *Thorough cleaning* upkeep over.
- **The animal's card in parts.** *Overview*, *New record*, *Health*, *Care*, *Genetics and origin*, *Photos and papers* and *Sale* are tabs instead of one long page. The overview keeps the figures, the latest records and the charts. *Record (PDF)* and *Remove* moved to *Genetics and origin*.
- Choosing a food item sets the kind of food by itself, so the two can no longer contradict each other.
- A long menu of plants shows the twelve this animal gets most; the rest is behind *Other plants*.
- A thorough cleaning that falls due no longer asks you to order a spare part.

## 0.6.1

- **The export works with a logo.** *Your data → Download export* ended with an error once a breeder's logo was set. The logo is now in the export too and comes back with it.

## 0.6.0

- **Scan a label from inside HissBook.** A phone or tablet has a scan button in the top bar of every page, and a large one on *Find* and *New entry*. In the Home Assistant app for iPhone and Android it opens the app's own scanner: point it at a label and the quick actions of that animal or place open, without the phone's camera app, a browser or a notification in between. It reads the tag codes and the add-on's own `HK:` codes.
- Without the app – in Safari or Chrome – the same button takes one photograph and HissBook reads the code in it. The photograph is not kept. It works over plain http, where a browser gives a web page no live camera.

## 0.5.0

- **Is it growing as it should?** A young animal's card has a new fact, *Growth*: *Growing well*, *Worth a look* or *Needs attention*, with its age, the usual weight for that age and its gain per week lately. *History → Weight* has a panel that says why in plain sentences and draws the animal's weighings by age over the usual band. It judges the trend, never one week: a juvenile that has not gained for three weeks is worth a look, for five weeks or one that loses needs attention; a grown animal is judged only for losing. Without a hatch date only gain and loss are judged. Bearded dragon first; snakes get the fact once their curves are in the catalogue.
- Catalogue 3.7.0: the usual weight and total length by age for the bearded dragon (`growth_references.yaml`).

## 0.4.2

- **A tick you can see.** In the salad forms and on *Salad for several animals* every chip – animal, plant, supplement – shows its checkbox: an outlined chip with an empty box is not ticked, a filled chip with a ticked box is. The place under a ticked animal is readable again.
- **The salad round is in plain sight**: *Salad round* in the side menu right under *Animals*, in *More* and *New entry* on a phone, as a filled button in *To feed* on the overview and on the animal list, and as *Same bowl for more animals* in an animal's salad form.

## 0.4.1

- **Lamb's lettuce for a leopard tortoise.** The salad forms offered a species only the plants the catalogue had rated for it, so a leopard tortoise was never offered lamb's lettuce or Chinese cabbage, and the salad round left it out of a bowl with them. A plant nobody has rated for a species is now offered and accepted unless it is poisonous; a plant rated *never* is still refused.
- Catalogue 3.6.0: verdicts on the leaves people buy for the leopard and the sulcata tortoise.

## 0.4.0

- **Salad for several animals.** A new page (*Overview → To feed → Salad for several*, or *Animals → Salad for several*) feeds one bowl to animals in different places at once – the tortoises in one pen and the bearded dragons in a cabinet. Tick who got it (grouped by kind, with the place of each), tick the plants and what the bowl was sprinkled with, and tap once. Every animal gets a feed of its own, checked against its own species; one that should not eat something in the bowl is left out and named, and the rest are fed. The page starts at the last bowl and with the animals that had a salad in the past week ticked.

## 0.3.0

- **Animals by kind.** The animal list is split into sections – snakes, lizards, tortoises, water turtles and so on – each with its count, and a row of chips at the top shows one kind in a tap. The species filter is grouped the same way.
- **A salad in one go.** An animal that eats plants gets a salad form of its own: tick every plant that went into the bowl (polníček, Chinese cabbage, …), add anything else in words, tick what it was sprinkled with, and tap *Fed*. It is one feed, written as the food group most of the bowl is in, with every plant named. The form starts at the last bowl.
- **Calcium on a salad is kept.** A supplement given on plants used to be dropped when the feed was saved; it is now recorded, as it is on insects. A mouse is still never dusted.
- An animal that eats both – a bearded dragon – has the salad and *Insects and other food* as two separate forms, so the insect form no longer lists the greens and the salad no longer asks for a count.

## 0.2.0

**HerpKeeper is now HissBook.** The add-on has a new name, slug (`hissbook`) and logo.

- Home Assistant sees the renamed add-on as a new one. **Moving from HerpKeeper:** on HerpKeeper 0.1.1 press *Your data → Back up now*, stop HerpKeeper, then install and start HissBook. Its first start takes over the newest backup from `/share/herpkeeper/backup`, from a database you put into `/share/hissbook/restore`, or from the folder or file named in the new option `restore_from` (e.g. `/share/nas/herpkeeper/backup`), with every record. Point `media_path` at `/share/herpkeeper/media` to keep your photos and papers where they are. Uninstall HerpKeeper once everything is there.
- New installs keep their files under `/share/hissbook`.
- Entity IDs (`sensor.herpkeeper_*`), MQTT topics and NFC/QR tag codes stay as they were, so dashboards, automations and stickers keep working.

## 0.1.1

- **Back up now** on the *Your data* page: copies the database to the backup folder on the share at once, as the nightly backup does, and shows when the last backup ran.
- Groundwork for the new name: a fresh install with an empty database takes over the newest sound database from `/share/hissbook/restore` or from the old backup folder `/share/herpkeeper/backup`. An existing database is never replaced, and the source file is only read.

## 0.1.0

First public release. HerpKeeper was developed and used daily in a private
installation through versions 0.0.1–0.0.115; that history is kept, in Czech,
in [`docs/HISTORY.cs.md`](https://github.com/johhn212-ai/ha-addon-hissbook/blob/main/docs/HISTORY.cs.md).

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
