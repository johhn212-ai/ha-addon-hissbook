# HissBook

Records for a reptile collection, breeding projects and feeder colonies, available as a panel in the Home Assistant sidebar.

## Installation

1. In Home Assistant open **Settings → Apps → App store** (older versions: **Settings → Add-ons → Add-on store**), then **⋮ → Repositories**.
2. Add `https://github.com/johhn212-ai/ha-addon-hissbook` and close the dialog.
3. Find **HissBook** in the store, **Install**, then **Start**. Turn on **Show in sidebar**.
4. Before the first start, set **currency** (and **language**, if the browser's should not decide) under **Configuration**.

The repository used to be called `ha-addon-herpkeeper`. If you added it under that address, keep it: GitHub forwards it to the new one. Home Assistant derives the app's identity from the repository address, so replacing the address would install HissBook again as a new app, without your data.

Runs on amd64 and aarch64 (Raspberry Pi 4/5, Home Assistant Green and Yellow). The database lives in the add-on's own storage and goes into every Home Assistant backup; photos, papers and nightly copies go to `/share/hissbook`.

### What the add-on is allowed to do, and why

- **Home Assistant API** – to read the states of the sensors you link to a place, to send reminders through your notify service and to hear NFC/QR tag scans.
- **Supervisor API** – only to read its own Ingress address (for the links in notifications) and the MQTT broker's details, when you have one.
- **MQTT (optional)** – to publish HissBook's own entities (animals due to be fed, low stock, …). Without a broker the add-on works the same, just without those entities.
- **`/share`, read and write** – photos, papers and backups.

Nothing is sent anywhere else: no telemetry, no cloud.

## How it fits with Home Assistant

Home Assistant measures and controls the enclosures (temperature, humidity, lights, UVB, heating) and raises alarms. HissBook keeps the records: animals, genetics, feeding, sheds, weights, pairings, clutches, incubation and feeder stock. It only reads Home Assistant entities and sends reminders through a notify service.

## Who can use it

Every Home Assistant user sees **HissBook** in the sidebar, not only the administrators: a family collection is fed, weighed and cleaned by the whole household. Everyone can do everything in the panel. What each person records carries their name — a feeding, a weighing or a shed on the animal's timeline, a stock movement on the colony — so you can always see who wrote what.

Home Assistant registers the panel once and keeps it as it was registered. If an account that is not an administrator does not see HissBook after you installed or updated the add-on, turn **Show in sidebar** off and on again on the add-on's page, then restart Home Assistant Core. Sign in to that account again afterwards.

Bringing an export back is accepted only into an installation that holds no records of its own, so nobody can overwrite the collection that way. Removing an animal takes it off the list but keeps its records. If a Home Assistant account should not see the panel at all (a guest or a wall tablet), hide it in that account's own sidebar settings; that hides it, it does not lock it.

## Getting around

On a wide screen the menu is down the left side; when Home Assistant's own sidebar leaves less room it folds to a column of icons, each named when you point at it. On a phone it is a bar along the bottom: **Overview**, **Animals**, **+**, **Feeders** and **More**, which lists every other part as a tile.

The box at the top opens what you type or scan into it. An animal's code or identifier opens that animal, and a place's label (`HK:` and its name) opens the place. A name opens the animal called that, and a place only when no animal is — a terrarium named after the animal in it opens the animal, its label the terrarium. Any other word searches the animals by identifier and name: one match opens it, several open the list narrowed to them. On a phone the magnifier at the top opens the same box.

**New entry** — the **+** — gathers every form that adds something: a new animal, a pair, feeder stock, a colony, an expense, a reminder, housing, a species. A feeding, a weight or a shed is written on the animal's own page, so the same page starts with the box to find the animal and a link to the overview's feeding round.

## Storage

Photos, documents and backups are written to Home Assistant's own share by
default — `/share/hissbook/media` and `/share/hissbook/backup` — because that
is the one folder every installation has. Nothing needs setting up for the add-on
to work.

They belong on a NAS all the same, because a share that lives on the same disk as
Home Assistant is not a backup of it:

1. Create a shared folder on the NAS with a dedicated user that can access only that folder.
2. In Home Assistant go to **Settings → System → Storage → Add network storage**, choose usage **Share** and name it, for example, `nas`.
3. Set `media_path` to `/share/nas/hissbook/media` and `backup_path` to `/share/nas/hissbook/backup`.

The database stays inside the add-on and is included in Home Assistant backups.

### Your data

**Overview → Backup → Export all data** downloads one ZIP with every table the add-on keeps, twice: as CSV to open in a spreadsheet and as JSON to bring it back. A `manifest.json` says which version made it and how many rows each table had. The values are the ones the database holds: times in UTC, amounts with two decimals, choices as their stored values rather than a translated label.

An export is brought back on the same screen, but only into an install that has nothing of its own yet — no animals, places, cabinets, racks, colonies, events, sales or reminders. It replaces every table, the catalogue included, in one step, and the links between records are checked before anything is kept: an export whose records do not hold together, or one made by a version that kept its records differently, is refused and nothing changes. To move a collection to another Home Assistant, install the same version of the add-on there, copy the media folder (`media_path`) to the same place on the new share — photos and documents are files there, and the export holds only their records — bring the export back, and update afterwards.

## Photos and paperwork

Each animal's card takes photographs and documents. A photograph is converted to
WebP at most 1600 px on its long edge, with a 400 px thumbnail for the lists, and
the camera's metadata — including where the picture was taken — is not kept. HEIC
straight off an iPhone is accepted, as are JPEG, PNG, WebP and PDF; anything else
is refused, and so is a file over 15 MB. The type is decided by what the bytes
are, not by what the browser calls them.

When the share is not reachable the card still works: the gallery says so and the
upload is refused with a message instead of an error page.

## An animal's page

**Came to the collection** on the animal's form is the day it arrived — bought, swapped or taken in — beside the day it hatched; it shows under the name and in the details. It cannot be in the future or before the hatch date. A plan fulfilled as a purchase fills it with the day it was fulfilled.


The page opens on the animal: its newest photograph (or the species' picture, marked as such and credited as its licence asks), its name, morph, species and status. Under that, a row of tiles says what a keeper opens the page for — when it last ate and when the next feed is due, counted the way the overview counts it (a refusal does not count as a meal, days are counted in the time zone set in the options, and a late feed is marked); its last weight with the change since the weighing before; its last length; its last shed, for a species that sheds; and where it lives, with **Move** and when its water was last changed and the place last cleaned.

The card is in parts, one tab each: **Overview** (the tiles, the latest records, the weight chart and what it was fed), **New record** (the quick log), **Health** (cases and quarantine), **Care**, **Genetics and origin** (with the details, the pedigree, **Record (PDF)** and **Remove**), **Photos and papers** and **Sale**. A number beside a tab is what waits there: feeds to confirm, open health cases.

### The quick log

The quick log is in parts. **Feeding** shows what is being fed — the food,
the size and where it comes from (a litter or a bin of your stock, or bought
in), how many, how it was offered, what it was dusted with — and starts at the
animal's last feed, which is named beside the heading. **Fed**, **Refused** and
**Offered** send it, so one tap repeats the usual meal and the record always
says what it was. A size fed from the stock that is no longer held starts
empty rather than as bought in, so a tap never takes it off nothing. **Water
and cleaning** is one tap each: *Fresh water*, *Mess picked out*, *Cleaned all
through*. They are written about the place, so animals living together share
them, and the place's own page lists the latest. *Cleaned all through* also
starts the place's *Thorough cleaning* upkeep over, if it has one; taking the
record back puts that countdown back. **Shed**
records a shed (whole unless a part is ticked) or blue eyes; **Weight and
length** and **Other records** (note, supplement, stool, a symptom) follow.
The last-fed tile names the last meal under its date, and the note after a
record says what was recorded.

**Feeding in parts of the day.** A bearded dragon gets its greens in the
morning and its crickets in the evening: write each as its own feed, when it
is given. The last-fed tile then lists the whole day by its parts — *Morning:*
greens, *Evening:* 8 crickets — with a refusal of the same day beside the meal.
The part of the day comes from the time of the feed (morning from 4:00,
afternoon from 12:00, evening from 17:00, in the time zone set in the options),
and the feed form starts at the last feed given at the part of the day it is
now: the greens in the morning, the crickets in the evening.

### History

**History** at the top of the page, or a tap on the *Last fed*, *Weight*,
*Length* or *Last shed* tile, opens everything recorded over time, in tabs:

- **Feeding** — for 30 days, 90 days, a year or all of it: days fed (and how
  many in several parts), feeds and refusals, the share eaten, the average gap
  between meals; a table of every food with how often it was given, eaten and
  refused, pieces eaten of pieces offered and when it was last given; and the
  feeds day by day, by parts of the day, with times.
- **Weight** — the chart and every weighing with the difference and the days
  since the one before.
- **Length** — a chart and a table for each kind of measure (total, SVL…),
  never mixed on one line.
- **Sheds** — every shed and blue phase.

**When, if not now**, at the top, applies to whichever part is sent. Left
empty, the record is made now. Filled in, it lands on that day and time: the
feed of Saturday typed in on Monday counts on Saturday in the last-fed tile,
the feed plan and the charts, and a feed taken from the stock comes off the
litter as it stood that day. A time in the future, or more than five years
back, is refused. A record written for an earlier day is past the undo window
at once; the note after it offers to take it back anyway.

## Feeding a round

The overview's **To feed** list has **Fed** and **Refused** on every row. A tap records the staple feed, offered the way it was last time, and brings you back to the list with the entry you just made and **Take it back** above it; the animal you fed drops off the list, so a round is done without leaving the overview. The details — what exactly, how many, from which litter — are on the animal's own page.

## Where an animal lives

Every move is written down: which place, when, and why — arrival, a grow out, a
pairing, quarantine, a sale. `Animal.enclosure_id` is only the current answer,
and the question that matters after a mite outbreak is who was in that box in
March.

The panel checks the place against the housing rule for the species and says so
when it is too small, both on the move screen and on the first screen, because
an animal grows out of its box without anybody moving it. The check is advice,
not a gate: it is said once and the move goes through on a second press. A rule
marked **strict** refuses instead, which is what marking it strict is for.

The shipped rules are the minimums the hobby commonly states, keyed on weight
because a weight is written down at every feed and a length is measured once a
year if at all. They are defaults — edit them to your own practice. Where no
weight and no length are on record, nothing is claimed.

## Labels

Every animal's identifier can be printed as a code: **HK:PR-0001**. The
**Labels** button above the animal list opens a sheet laid out for paper — a
code, the identifier, the name and the latin name per label — which prints
straight from the browser.

The box at the top of every page reads them back. A hardware scanner types what it
reads and presses enter; a phone camera reads the code out for you to type; and
either way `HK:PR-0001`, `hk:pr-0001` and plain `PR-0001` are the same code. A barcode off a feed bag opens no animal: the list it lands on says nothing matches.

Places get labels too. **Labels of places** on the housing list, on a cabinet or
on a rack prints one label per box, terrarium or incubator, in the order they
stand: cabinet by cabinet and rack by rack, bottom level first, then shelf by
shelf, left to right. Their code is the
place's name — `HK:T1`, `HK:A-1B` — so the box at the top reads it back and opens the place's card with what lives there. An animal's identifier wins when a place is
named like one. Rename a place and print its label again.

The code is the identifier and not a web address on purpose. The add-on's
address is the Supervisor's ingress path, which differs on every installation
and changes when the add-on is reinstalled, so a sheet printed today would be a
sheet of dead links next year.

### Scanning with a phone

On a phone or a tablet every page has a scan button in the top bar, and *Find*
and *New entry* have a large one. It reads both kinds of label: the add-on's own
code opens the animal or the place, a tag for Home Assistant its quick actions.

- **In the Home Assistant app** (iPhone and Android) it opens the app's own
  scanner. Nothing leaves the panel: no camera app, no browser, no notification.
- **In a browser** it takes one photograph and the add-on reads the code in it.
  The photograph is not kept. A browser gives a web page the live camera only
  over https, so this is what works everywhere.

### Tags for Home Assistant: NFC and the phone camera

Tick **Codes for Home Assistant (NFC, iPhone)** on either sheet and every QR
code carries the animal's or place's Home Assistant tag instead,
`https://www.home-assistant.io/tag/hk-a-…` (`hk-p-…` for a place), and the tag
ID is printed under the label. The ID is made from the record's own identity,
so it survives a rename, a move, a backup and a reinstall.

The Home Assistant companion app understands such a tag on Android and on
iPhone alike:

- **Camera:** point the phone's camera at the QR code; the app opens.
- **NFC sticker:** write the tag ID to a sticker in the app (Settings →
  Companion app → NFC tags on Android, App configuration → NFC tags on iPhone),
  or with **Write to an NFC tag** in Chrome on Android. An iPhone XS or newer
  reads it from the lock screen; Android whenever the screen is on.

Home Assistant then fires `tag_scanned`. With the option `tag_scans` on (the
default) the add-on listens for it, and for a tag of the collection sends a
notification **to the phone that scanned** (its `mobile_app_…` service, or
`notify_service` when that is not found). Tapping it opens the **quick
actions**: the feed form with the food, the count and how it was offered, a
salad for an animal that eats plants, water and cleaning, shed, blue eyes,
stool, a weight, the doses due; for a place, its water and cleaning, everyone
living there with fed / refused / offered, one feed for all of them, and its
upkeep. Every tap comes back to the same page with **Undo**, so several
things are done in a row. The overview also offers the latest scan at the top for five
minutes, so nothing is lost when a notification does not arrive. The same
event can drive your own automations.

## Voice and scripts

A Home Assistant script, an automation or a voice assistant can write records
into HissBook and ask it questions. It fires the event `hissbook_request` and
HissBook answers with `hissbook_response` that carries the same `request_id`.
Firing events needs an administrator, so only what you set up in Home Assistant
can do it. The option `ha_requests` (on by default) turns it off.

**Writing takes two steps.** `log` checks the record and returns it as a draft:
what would be written, for whom, and a four-digit `draft` code. Read it back to
whoever said it, and after a yes send `confirm` with the code. A draft waits
three minutes, and a `confirm` within two seconds is refused, because nobody
can have answered yet.

| `action` | Sends | Answers |
|---|---|---|
| `log` | `kind`, `animals` and the fields below | `draft`, `entries` |
| `confirm` | `draft` | `written`, `entries` |
| `cancel` | `draft` | `cancelled` |
| `undo` | – | takes back the records last confirmed, within ten minutes |
| `status` | `animals` | last meal, weight, length, shed, water, days to the next feed |
| `due` | – | who is to be fed today, who waits for a feed to be confirmed |
| `animals` | – | everyone kept |

| `kind` | Fields |
|---|---|
| `feed` | `food` (empty = the usual one), `count`, `outcome` (`taken`, `refused`, `partly` with `eaten`, `offered`), `dusted` (`calcium`, `d3`, `multivit`) |
| `weight` | `grams` |
| `length` | `mm`, optionally `measure` (`total`, `svl`, `scl`, `other`) |
| `shed` | `stage: opaque` for blue eyes, `complete: false` for an incomplete one |
| `cleaning` | `scope: full` for a thorough one |
| `water`, `defecation` | nothing more |
| `note` | `note` |

Every record also takes `when` (local time, `2026-11-28T19:30`), `user` and
`note`. `animals` is one name or several with commas; a kind in the plural
means all of them. Every answer has `ok`; when it is `false`, `error` says why
and `options` lists what there is to choose from.

```yaml
script:
  weigh_king:
    sequence:
      - variables:
          request_id: "{{ now().timestamp() }}"
      - event: hissbook_request
        event_data:
          request_id: "{{ request_id }}"
          action: log
          kind: weight
          animals: King
          grams: 912
      - wait_for_trigger:
          - trigger: event
            event_type: hissbook_response
            event_data:
              request_id: "{{ request_id }}"
        timeout: 10
      # wait.trigger.event.data.draft is the code to confirm with
```

## Weighings

A weighing more than three times, or less than a third of, the one before it is
questioned rather than stored: that is what a missing or an extra zero looks
like, and no kept reptile does either to itself inside three months. Past three
months a growing juvenile genuinely can, so the question steps aside.

It is asked once. The keeper is standing at the scale and can see which it is,
so pressing **Record it anyway** stores the figure as typed. Nothing is
refused that was not already outside what a scale shows.

## Changing a place

The housing description is how a collection is built: twenty boxes in a rack are
twenty lines of YAML and one upload. It is not how a collection is corrected.
Every box, terrarium and incubator has a **Change** button on its own card, and
from there you can rename it, measure its floor, add or remove a target range,
attach or detach a Home Assistant entity, and add or remove a part that wears
out.

A box in a rack takes its floor from the column it sits in, so that figure is
not typed on the box — the rack is what to change.

A rack has its own **Change** screen: the name, the shelves, the pitch, the
divider, the position pattern, and the columns. Adding a column adds a box on
every shelf; removing one takes its boxes with it. **Nothing here ever loses a
box with an animal in it** — shrinking a rack past an occupied box is refused
and the boxes are named, so you move the animals first.

Every box is named from the rack's pattern, so renaming the rack renames its
boxes and printed labels stop matching. The screen says so before you save.

A cabinet has its own **Change** screen too: its outside measurements, its
panels and plinth, and the compartments cut into it. The origin of a compartment
is the inner bottom left corner and height grows upwards, the way a drawing is
read. A cabinet will not shrink past its own compartments, and a compartment
that holds an animal is not removed; a rack compartment is only detached, and
the rack goes on existing.

The file is still the fastest way to describe a whole collection at once. The
screens are for correcting it afterwards.

## Upkeep

A UVB tube still lights long after it has stopped emitting anything useful, so
the add-on records the age of a part rather than its state. The housing
description gives each part its interval; the **Upkeep** screen counts from it
and says what is overdue and what falls due within a fortnight, which is long
enough to order a tube and have it arrive. The first screen shows the same
thing.

Not every action resets the clock. Replacing a part does, and so does fitting
one. Checking it does not — a checked tube is the same age it was. Cleaning
resets substrate and a filter and nothing else. A part that was taken out is
retired rather than overdue.

A part with no fitting date and nothing on record says its age is not known,
because that is the tube worth knowing about: a silent pass looks exactly like
a part in order.

## Housing

### Putting animals into a place

An animal is moved from its own card (**Move**), and just as well from the
place: a terrarium's or a box's page has **Put an animal here** – the animals
without a place first, then those of the species the place is meant for, then
everyone else with where they live now – with a reason and a note. A rack's
page has **Put animals into the boxes**: pick an animal for each empty box and
put them all in at once. The size check is the same as on the animal's card: a
strict housing rule refuses, a place smaller than the rule asks for is said
first – on a box's page you can then confirm it, in the rack's form that box is
left out and named. Every move is written in the animal's history.

### Building with the guide

**Housing → New housing** builds a cabinet, a rack or a single terrarium from the few figures you can take with a tape measure. The drawing beside the form follows every figure, and nothing is saved until you press **Create**.

- **Cabinet with compartments**: the outside width and height, the panel and the plinth, then the levels from the bottom up — what each holds and how tall it is. Every level spans the whole inside, with a board as thick as the panels between two levels. A rack level is filled with a rack made of the same boards: its columns share the width and its shelves share the height equally, rounded down to whole millimetres. Give the inner depth of a terrarium and it becomes the floor of every terrarium and incubator in the cabinet; leave it empty and the floor stays unmeasured rather than guessed.
- **Rack of tubs**: shelves, columns, the column width, the shelf pitch, shelf and divider thickness, and the tub — from the catalogue, by its own three measurements, or later.
- **Terrarium on its own**: a terrarium, incubator or quarantine box with its floor.

Pick how the boxes are coded — `1A`, `A1` or `1-1` — and a room from the list or a new one by name. A level without a name is named after the cabinet and its number, `S2-1`, and the boxes of a rack in it after that: `S2-1-3B`.

A plan that does not fit is drawn with the problem named — the levels taller than the inside and by how much, a tub wider than its column or taller than its shelf — and is not created. A name another cabinet or rack already has, or a box code another place already carries, refuses the whole plan: nothing is left half built. Without JavaScript the drawing is updated with **Redraw**. Compartments side by side on one level — a terrarium beside an incubator — are added afterwards on the cabinet's **Change** screen.

### Building from a description

A collection can be described once in a file and read in, instead of being typed into the panel cabinet by cabinet. Put the file where `housing_file` points — `/share/hissbook/housing.yaml` by default — and press **Read the housing description** on the Housing screen. Reading the same file again changes nothing, so a correction is made in the file and read in once more.

Everything is in whole millimetres, the figures from the joinery drawing or the tub's data sheet. Names are yours; the rest is measured.

```yaml
version: 1

rooms:
  - name: breeding room

box_models:                     # the tubs you buy, so a rack can name one
  - code: LP10
    vendor: Some vendor
    name: Tub 10 l
    width_mm: 234
    depth_mm: 550
    height_mm: 88

racks:
  - name: R2
    label: Snake rack
    room: breeding room
    shelf_count: 9              # how many shelves
    shelf_pitch_mm: 94          # shelf to shelf, centre to centre
    shelf_thickness_mm: 4
    divider_mm: 18              # the upright between two columns
    column_labelling: letter    # number, letter or custom
    columns:
      - width_mm: 244
        box_model: LP10
        repeat: 3               # three columns of this width
      - width_mm: 178
        box_model: LP6

cabinets:
  - name: S1
    label: Breeding cabinet 1
    room: breeding room
    width_mm: 1000
    height_mm: 2600
    panel_mm: 18                # side panel, taken off the clear width
    plinth_mm: 100
    levels:
      - level: 1
        y_mm: 0                 # clear height above the floor
        height_mm: 600
        sections:               # left to right
          - kind: drawers
            label: drawers
            width_mm: 646
          - kind: empty
            label: free
            width_mm: 300
      - level: 2
        y_mm: 1116
        height_mm: 860
        sections:
          - kind: rack
            label: rack
            width_mm: 964
            rack: R2            # the rack above goes in here
      - level: 3
        y_mm: 1994
        height_mm: 570
        sections:
          - kind: terrarium
            label: T1
            width_mm: 964
            floor_width_mm: 964
            floor_depth_mm: 582

circuits:                       # what feeds a place
  - name: S1-RACK-LOW
    label: rack, lower zone
    kind: heating
    rack: R2
    breaker: F1
    bimetal_c: 60               # the cut-out setting

climate_targets:                # what a place should hold
  - enclosure: T1
    role: temp_warm
    day_min: 31
    day_max: 32.5
    night_min: 24

maintenance:                    # what wears out in it
  - enclosure: T1
    kind: substrate
    label: beech chips
    interval_days: 42
```

A compartment's `kind` is one of `terrarium`, `rack`, `incubator`, `technical`, `storage`, `wardrobe`, `drawers`, `appliance` or `empty`. A rack is measured against the compartment it goes into before it is accepted: one millimetre too wide or too tall is refused, with the figure that is wrong.

The boxes of a rack are created for you, one per shelf and column, and each is named after the rack and its position — `R2-1A`, `R2-9D`. Entities are then attached wherever they belong: to a box, a shelf, a column, the whole rack, a compartment, the cabinet, a circuit or the room. A box reads whatever reaches it, most specific first, so one probe on a shelf serves every box on that shelf.

## Papers

**Papers** (in the menu) lists the papers of every animal at once - proofs of
origin, invoices and anything else uploaded against an animal, with the
issued ones - newest first, to filter by kind or find by code, name or file
name. **Upload a paper** keeps a PDF or a picture against the animal picked.
**Issue a document** makes the certificate of origin and genetics or the
animal record from the records, with the logo and contacts from **My
breeding**: **Show the PDF** opens it, **Issue and keep it** also stores it
against the animal with the day it was issued (a certificate as its proof of
origin). Files are kept on the media share, as photos are.

## My breeding

**My breeding** (in the menu) holds who keeps the collection: the name of the
breeding, a line under it, phone, e-mail, website and town, and the logo. The
logo is uploaded as a PNG, JPEG, WEBP or HEIC picture; with **Make the white
round it clear** the plain white touching its edges becomes clear while white
inside the drawing stays, and it is cropped to the drawing. It is kept in the
database, so a backup and an export carry it.

Once set, the logo replaces the add-on's mark at the top of the menu, and it is
printed at the top right of the certificate of origin and the record card, on
every label (animals, places, a cage's tag) and on the **Price list to print**
in Shop. The name and contacts sign the certificate's and the record card's
foot line and the end of an advert. Without a name here, the certificate uses
the *breeder_name* option.

## Options

| Option | Meaning |
|---|---|
| `language` | `auto`, `cs` or `en` |
| `theme` | `auto` (follows the device), `light` or `dark` |
| `palette` | `terarium` (warm), `velin` (cooler, darker) or `jarvis` (always dark, cyan, like the Jarvis Home Assistant theme) |
| `density` | `comfortable` or `compact` |
| `timezone` | Empty = Home Assistant time zone |
| `currency` | ISO 4217 code of your own currency, e.g. `EUR`, `CZK`, `USD` (default `EUR`). Costs, sales, budgets and paid prices are in it |
| `breeder_name` | Printed as the breeder on a certificate of origin; empty prints none |
| `media_path` | Folder for photos and documents |
| `backup_path` | Folder for nightly database backups |
| `housing_file` | Where the housing description is read from |
| `restore_from` | Only for the first start of an empty install: a folder of backups (the newest is taken) or one `.db` file to start from, e.g. `/share/nas/herpkeeper/backup` when moving from HerpKeeper. Never replaces an install that has records |
| `backup_keep_days` | How long backups are kept |
| `notify_service` | Notify service for reminders, empty = in-app only |
| `notify_time` | When worked-out reminders are sent, `HH:MM`, default `08:00` |
| `weigh_every_days` | Days without a weighing before an animal gets a reminder, `0` = never |
| `cricket_max_age_days` | Warning threshold for stored cricket batches |
| `prey_percent` | Your rule for prey size: a rodent weighing this share of the animal's last weighing, default `10` |
| `ha_entities` | Publish the collection's needs as entities in Home Assistant, default on |
| `tag_scans` | Hear NFC tags and QR codes scanned by the companion app and answer with quick actions, default on |
| `ha_requests` | Take records and questions from Home Assistant scripts and voice assistants, default on |
| `dashboard_path` | Where **Back to the dashboard** leads, a Home Assistant path such as `/jarvis-mobil`; empty = the default dashboard of whoever is signed in |

## Look

The options `palette`, `theme` and `density` set the look everyone sees. Each keeper can pick their own under **More → Look** (in the side menu on a wide screen): the palette — **Terárium**, warm with sandy accents and Space Grotesk headings, **Velín**, cooler and darker with green accents and Sora headings, or **Jarvis**, always dark with cyan accents, glass cards and headings in capitals, to match dashboards in the Jarvis Home Assistant theme — light, dark or automatic by the device, and comfortable or compact. The choice is kept in that browser only, in a cookie, so the phone by the racks can be dark and compact while the computer upstairs is not; **Use the add-on's options** forgets it. Every combination keeps text readable against its ground (4.5:1 or better).

Opened from Home Assistant, every page has a **Back to the dashboard** button at the left of the top bar, and the overview starts with a **Home Assistant** tile. Both switch the Home Assistant frontend around the panel to the dashboard without reloading it; the option `dashboard_path` chooses which one.

## Catalogue

The catalogue is in five parts, with a row of tabs at the top of every list and card in it: **Kept species**, **Feeder animals**, **Plants**, **Substrates** and **Food and supplements**. On a phone the row scrolls sideways.

The catalogue is shipped as a package of its own, with its own version, shown next to the page title and on **Your data**. An export records which version of the catalogue it was made with.

- **Feeder animals** lists some thirty species kept as food, shelved by food group — rodents, larvae and worms, crickets, roaches and locusts — with a photograph, how the stock is counted (bred in litters, kept as a colony, bought in batches), what is in stock and how many colonies keep it. The mouse, the mastomys, the rat and the rabbit are there, and the house, Jamaican field, two-spotted and banded crickets, both locusts, four roaches, mealworms, superworms, buffalo worms, waxworms, black soldier fly larvae, silkworms, hornworms, both fruit flies, springtails, woodlice and three kinds of worm.
- A feeder's card reads like a species' care sheet: what it is, how it is kept and bred, how it is fed before it is fed on, who it suits, tips and what to watch out for, and what 100 g of it holds — water, protein, fat, calcium, phosphorus and the Ca:P ratio — where two sources measured it. Its sizes have their age, length and weight, the warning threshold and the stock of each now; then the colonies, which of the kept species eat its food group as their menus say, and the sources. Every photograph carries its author, licence and where it came from, and says so when it shows the adult beetle of a larva or a preserved specimen. **Change** edits the texts, the tips, the cautions and the sources in the language you are in, and **Add a colony** on the card starts the colony form on that feeder.
- **Substrates** lists every substrate with how many species rate it which way and whether its verdict holds for every species. Its card lists the species by rating, with the reason where one was written, the species nobody has rated it for, and the places it lies in now.
- **Food and supplements** starts with a table of every species against calcium, vitamin D3, a multivitamin, thiamine, gut-loading and vitamin C (for the guinea pig, which cannot make its own): give, not needed, or depends (on UVB, mostly), with how often an adult gets it. Below it is one block per food group: which species eat it and how much of their food it should be, the feeder animals and the plants that belong to it, and the species with no menu yet, which the feed form offers everything.

The **Kept species** part holds 45 species: snakes, lizards, turtles and tortoises, amphibians, invertebrates, and small mammals kept in a cage or a tank (gerbil, hamster, degu, chinchilla, guinea pig, pygmy hedgehog). It shows every kept species as a card with its photograph, its group, how experienced a keeper it wants and whether it is protected; a badge says how many you keep. Narrow it by group, to **Only what I keep** (living animals, not sold ones), or by a name — the Czech or English name, the Latin one or the code, typed with or without accents. The plants are cards too, and the poisonous ones are marked. Every photograph carries its author and licence.

A species' own page reads as a care sheet. Its photograph sits beside the figures that describe the animal — length, weight, lifespan, when it is awake, ultraviolet, winter rest — and a row of links under them jumps to any part of the page. The care sheet comes first, in two columns on a wide screen; the tables follow: target warmth and humidity, floor space by weight, the defaults a new animal gets, the menu, the supplements, the substrates and plants rated for it, and the sources every figure was checked against.

The **Supplements** panel has a block per topic: what to do, how it is given, how often for young animals, adults and breeding females, what to watch out for, and the sources that line was read in — at least two for every shipped line. A topic that is missing is one nobody has written down, which is not the same as not needed. **Change the supplements** edits them; a line you change becomes yours and keeps its sources, marked as your change, and a line you take off stays off after an update.

## Genetics and lines

**Genes** in the catalogue lists the species that have genes; a species' list finds a gene by its name, its abbreviation, a line or another name it is sold under (Black Axanthic finds Axanthic (TSK)). A gene's card says how it is inherited, its complex and the other alleles of it, the pairs the hobby names, what is reported for genotypes with it and how firmly, its lines and which of them are reported compatible, the other genes sold under the same name (the axanthics), who first produced it and when, its other names, your animals that carry it, and where all of it was read — with a link to its Morphpedia page. A gene that stands on one source says so. Where the genetics of the gene itself is disputed, as with Desert Ghost (one gene, or several), the card says so with the sources on each side.

On an animal's form, the field above each gene finds a gene as you type, by any of those names; picking **Desert Ghost (Bell)** or **Bell Line DG** fills in the line too. Withdrawn genes are not offered.

The central bearded dragon has its genes too: Hypo, Translucent (Trans), Leatherback (two copies make a **Silkback**, marked with what is reported about it), Recessive Leatherback, Dunner, Zero, Witblits (with Zero a **Wero**) and Silverback. Its colours and patterns — Red, Orange, Citrus, White, Tan, Blue, Coral, Tiger, Genetic Stripe, German Giant — are **line-bred (polygenic)**: bred up over generations, not one gene. One is recorded as **visual** only and leads the morph name (*Coral Translucent*); the calculator does not cross it and says beside the table which parent shows it.

Some names cover more than one strain. Desert Ghost is sold as the Bell, Enhancer and NERD lines, and nobody has proved that every pair of them is one gene. On an animal's genes, **Line** says which one it is and **Line verified** says whether a DNA test or the breeder's paperwork backs it. The catalogue lists which pairs of lines breeders report as one gene; a pair that is not listed is treated as not known to be one.

The calculator counts two lines that are not known to be one gene as two genes, so two visual animals of different lines give double hets and no visual. If a line is not recorded, the calculator counts the gene as one, as before, and says so. The same notes appear on a pair's page, and a pair with something in doubt is marked **!** in the season. Axanthic is different: VPI, TSK, MJ and Jolliff are four separate genes, and a pair that carries two of them is told so.

## Plans

**Plans** (in the menu next to the breeding season) keeps what is not an
animal yet: an animal **to buy**, a female **to keep back** from a clutch, a
**pairing idea** and **equipment** to get. A plan has a status (idea,
planned, came true, dropped), a **priority** (must have, would like, some
day), a season such as `2027/28`, a day to **decide by**, a species and sex,
morph options with the preferred one first, requirements, a budget (in your
currency) or a price in your currency or another one (EUR, USD, GBP, CZK, PLN;
never converted, summed apart), the animal it is meant to be paired with, the pairings a
holdback may come from, and the genes it should carry, written and checked
exactly as an animal's.

None of it counts as an animal: not in the overview's numbers, the capacity of
the housing or the entities in Home Assistant.

**The board.** At the top, the chosen season at a glance:

- **Room for animals:** adult places against breeders and holdbacks kept plus
  purchases and holdbacks planned – per species once places say which species
  they are meant for (Housing → place or rack → *Meant for species*).
- **Money for the season:** a budget you set, what the open plans will cost
  (their price, or their budget before there is one; euros are summed apart
  and not converted), what the plans that came true cost, and what is left.
- **Decisions due:** plans whose day to decide by is within three days or past.
  They are also in Reminders, under *Plans to decide*.

Below, tabs – animals, pairing ideas, equipment, archive – and in each the
plans going ahead and the ideas, as cards sorted by priority and decision day:
the species' picture, priority, season, morphs, price, offers, log, and a
warning when the genetics check finds something. **Go ahead with it** / **Back
to ideas** moves a plan without opening it.

**Offers** are a tab of their own: every animal or thing someone offers you –
what, species, sex, seller, price, currency, link to the listing, notes and
**pictures** (several at once from the phone; kept on the media share under
`plans/`). An offer can stay on its own, be **tied to a plan** it answers (and
taken off again – it stays among the offers), or a **plan can be made of it**:
a plan to buy for the coming season with the offer chosen in it. **Turn
down** asks for the reason.

**One plan's card** shows what it is, the genetics check with its partner, its
offers, pictures and the **log**:

- **Offers under the plan:** tie one from Offers or add a new one; **Choose**
  one and its price and sex become the plan's (an idea becomes planned).
- **Log:** dated lines you write – a note, a contact with a seller, an offer
  heard of, a decision – and the lines the add-on writes itself when the plan
  moves (status, season, price, offers, closing). Those cannot be removed.

**Steps, each confirmed in a dialog that says what it will do:**

- **It came true** (purchase, holdback, equipment): a purchase or holdback
  becomes an animal – species, sex, genes, bought in or bred here, for a
  holdback the parents from its pairing, the chosen offer's sex and seller.
  With the amount paid, in your currency, an expense is written in Money (animals or
  equipment) and the animal gets its purchase price; a purchase can start its
  quarantine today. The plan is closed and goes to the archive.
- **Postpone** moves the plan to the next season and keeps it open.
- **Close** as dropped (with a reason) or, for a plan that makes no animal, as
  come true. **Open again** brings a closed plan back.
- **Remove** is only offered for a closed plan, and takes its log and
  pictures; its offers stay among the offers.

Candidates passed over that were written as plans of their own before offers
existed are in the archive; open one and **Move it** – among the offers, or
under the plan it was offered for – where it becomes an offer turned down with
its price, reason and log.

A pairing's page lists the holdbacks planned from it; an animal's details show
the plan it came from and the open plans meant to pair with it.

**Add plans from a file** takes a JSON file `{"plans": [...]}` with the fields
of the form, `species` as a species code, `pair_with` as an animal code,
`pairings` as `[male, female, season]`, genes by any of their names, and
optionally `priority` and `decide_by` (`YYYY-MM-DD`). Plans are only added;
one entry that cannot be read adds nothing and is named.

## Selling an animal

The **Sale** panel on an animal's card takes a sale one step at a time. **Offer for sale** with an asking price and where it is offered sets the status to for sale and writes an advert from the records — species, morph, sex, when it hatched, its last weight, how its last five feeds went, its parents, the price in your currency and its code — ready to copy. **Reserve** holds it for a buyer, with a contact and a deposit if you took one. **Record the sale** closes it with the price paid and the day, which cannot be before the animal's last move; the animal leaves its place, and the move is written down as a sale. Once the sale is closed, **Forget the buyer** clears the buyer's name and contact for good; the price, the day and the channel stay. **Take off sale** returns an offered animal to the collection as a holdback.

**Certificate of origin (PDF)** prints the animal, its genetics and its parents and grandparents in the language of the screen, with the name from `breeder_name` as the breeder. Anything not on record is printed as unknown.

## Money

**Money** shows one breeding season at a time — July to June, written `2026/27` — with what the closed sales brought in, what was spent and the difference. The spending is your own expenses by category, typed on the same screen, plus the feeders bought in batches with a price on the feeder screen: count times price per piece, on the day the batch came in. A batch recorded with a price is counted already, so do not write it down again as food. A batch without a price costs nothing here, and an animal offered but not yet sold has earned nothing; nothing is estimated.

## Feeder stock

**Feeders** shows a card per feeder species a colony keeps — the rest are in the catalogue — with a bar for every size. The bars of one species share a scale, so a glance down them compares the sizes; a mark on a bar is where you asked to be warned, and a size below it turns amber (red when the records count to less than nothing). The thresholds themselves are under **Change when to warn** on each card.

### Breeding adults, notes and corrections

A rodent breeding colony and a roach bin have **Breeding adults**: males,
females and adults not sexed, written as the group stands from a day on
(`1.4.0`), with its history. They are not stock and are never offered as
food. Adults kept back from a litter are taken out of that litter's stock when
the litter is picked. The card shows the litters and young of the last year
and three months, young per litter and per female a month. Every colony has
**Notes**.

A litter is corrected (day, number born, note) or removed with the counts and
losses written against it, behind ✎ in its row; used-up litters are listed
apart. A record in the colony's history – a purchase, a harvest, a count, a
loss – is corrected (how many, day, price, supplier, note) or removed the same
way, and the stock is counted again without it. A record written by a feed is
changed on the animal's card; a sorting out of the mix is removed whole.

**Weaners into a grow-out cage.** A rodent grow-out box (New colony → grow-out
box) holds young without adults. **Move young to another cage** on a colony's
litters takes some or all of a litter into another colony of the same species:
there they are a group of their own with the same day of birth, so they keep
growing through the sizes (hopper, weaned, adult); here the litter keeps its
history and a transfer out. The stock as a whole does not change. Young bought
in, or moved into the cage before anything was written, go straight into it
with **Add young**: give the day of birth, or pick **the size they are now**
and the day is worked out from the middle of that size's ages (the note says
it is an estimate).

**Keeping the colony.** A colony's card opens with **Keeping the colony**: what
is done to it again and again — feeding the feeders, water or gel, cleaning out,
fresh bedding, or a chore of your own — each with how often. **Set up the
usual** gives a new colony the usual round for its kind (mice: food and water
daily, fresh bedding weekly, a clean-out monthly; crickets: food daily, gel
every other day, a clean-out weekly), which you change to suit. **Done** writes
it down now, with a note (for feeding, what they got — the next time starts
from it) or a time in the past. Each chore says when it was done last and when
it is due; a chore without an interval is only written down. What is due today
or late across all colonies is at the top of **Feeders** with one tap each,
and in **Reminders** under *Feeder colonies*. A colony removed takes its chores
with it; a closed one is not asked about.

**Selling feeders.** Feeders are sold in **Shop** (in the menu). *Sell* lists
every size of every species a colony keeps, with what is in stock and the price
each from the price list; type how many of each went, the buyer and the day,
and the order is written in one go. Rodents are taken out of the litters that
are that size today, the oldest first, whichever cage they are in; other
feeders out of the bins that hold them. *Animals* is the selling of animals:
the ones on offer and reserved, each with **Write the sale down** (price,
buyer, day) and, folded away, reserve with a deposit, change the asking price
or where it is offered, take it off sale or let a reservation go; below,
**Put up for sale** lists the animals that can be offered, young first, to
tick and price in one go. These are the same steps as on an animal's own card,
which keeps the advert and the certificate. *Price list* is a price a piece for
each size. *Sales* lists the feeder orders, each taken back as one (the
animals count as in stock again), and the animals sold.
What a sale brought in counts in **Money**.

**Costs and sales of a colony.** A colony's card has **Costs and sales**: write
down what was bought for it (granules, gel, bedding) and what it cost; it
counts in Money as *Keeping the feeders*. The panel sets what was spent this
season against what the colony's feeders sold for.

**A tag on the cage.** Under *Keeping the colony*, **A tag for the cage** gives
the colony a Home Assistant tag: print its QR code or write it to an NFC
sticker. Scanned with the Home Assistant app it opens the colony's card on
what is due, with Done beside each chore.

**Remove the colony** asks first and names what goes with it: the litters, the
stock records, the breeding adults. Feeds taken from it stay on the animals'
cards; only what they took out of the stock goes. To keep the history, close
the colony instead.

## Feed plan

*Feeders → Feed plan for two weeks* works out what the rodent eaters will need over the next fourteen days and whether your litters cover it.

- Each animal whose staple is rodents is fed on its species' interval (the juvenile one while it is a juvenile), counted from its last accepted feed, one rodent a feed. Never fed, or overdue: today.
- The size is the one whose typical weight (`unit_weight_g` of the feeder size) is nearest `prey_percent` of the animal's last weighing; on a tie the smaller. An animal never weighed, or sizes without a typical weight, get no size, and the plan says so.
- The litters are aged day by day through the fortnight, and each feed is taken from the oldest litter that is the right size on that day. Litters not yet born and rodents bought frozen are not counted.
- For each size: what is wanted in 7 and 14 days, what is in the litters today, and the first day a feed goes uncovered, with how many feeds go short. A shortfall is also a reminder.

## Reminders

The Reminders screen lists what is due now and what you wrote down yourself.

- **Worked out from the records, never stored:** animals due to be fed, animals not weighed for `weigh_every_days`, upkeep that is due, clutches within three days of their hatching window, feeder sizes running low or counting below zero, a size the feed plan says runs out within two weeks, and a batch of crickets older than `cricket_max_age_days`.
- **Your own reminders:** the vet on Thursday, a tube to order. Once or repeating every so many days, about one animal or about nothing in particular. A repeating one moves on by whole steps from its due date when you tick it off.

With `notify_service` set (the name from *Developer tools → Actions*, with or without `notify.`), the add-on sends one notification with everything new at `notify_time`, and your own reminders at their own time. Each thing goes out once: the same animal due on the same day is not sent twice, but a new due date is new. A feeder size that runs low again after it was topped up is news again. A tap on the notification opens the panel. "Send a test notification" on the Reminders screen tells you at once whether the service works.

With `notify_service` empty, nothing is sent and the screen still shows everything.

## Entities in Home Assistant

With `ha_entities` on (the default), the add-on tells Home Assistant what the collection needs, as entities under one device, **HissBook**, for automations and dashboards:

| Entity | What it says |
|---|---|
| `sensor.herpkeeper_feeding_due_today` | Animals due to be fed today, overdue ones and never-fed ones included |
| `sensor.herpkeeper_reminders_due` | Everything the Reminders screen lists as due now |
| `sensor.herpkeeper_stock_<feeder>_<size>` | How many of that size there are, for every feeder species you keep a colony of |
| `binary_sensor.herpkeeper_low_stock` | On while a size is below its threshold or counts below zero; the sizes are in its attributes |
| `sensor.herpkeeper_cricket_batch_age` | Days since the oldest cricket batch with anything left was bought |
| `sensor.herpkeeper_next_hatch` | Days until the next clutch's hatching window opens, 0 once it is open |
| `sensor.herpkeeper_last_backup` | When the last good backup finished |

With the Mosquitto broker add-on installed, the entities come through MQTT discovery: they keep their ids across restarts, and they turn *unavailable* the moment the add-on stops. A value is sent when it changes and everything every five minutes. Without a broker the states are written through the Home Assistant API every five minutes instead; Home Assistant forgets those at its own restart until the next round, and they have no device.

## Safety

HissBook is a record-keeping tool. Heating must be controlled by a hardware thermostat with a thermal cut-off; Home Assistant should only supervise it. Never rely on this add-on to keep animals safe.
