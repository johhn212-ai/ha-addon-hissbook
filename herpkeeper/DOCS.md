# HerpKeeper

Records for a reptile collection, breeding projects and feeder colonies, available as a panel in the Home Assistant sidebar.

> **Status:** early development. The add-on cannot be installed yet.

## How it fits with Home Assistant

Home Assistant measures and controls the enclosures (temperature, humidity, lights, UVB, heating) and raises alarms. HerpKeeper keeps the records: animals, genetics, feeding, sheds, weights, pairings, clutches, incubation and feeder stock. It only reads Home Assistant entities and sends reminders through a notify service.

## Storage

Photos, documents and backups belong on a NAS:

1. Create a shared folder on the NAS with a dedicated user that can access only that folder.
2. In Home Assistant go to **Settings → System → Storage → Add network storage**, choose usage **Share** and name it, for example, `nas`.
3. Set `media_path` to `/share/nas/herpkeeper` and `backup_path` to `/share/nas/herpkeeper/backup`.

The database stays inside the add-on and is included in Home Assistant backups.

## Housing

A collection can be described once in a file and read in, instead of being typed into the panel cabinet by cabinet.

The simplest way is to hand the file to the panel: on the Housing screen choose **Choose a description…** and pick the file. It is read in at once, wherever it is on the computer you are sitting at.

The other way is to leave it on the storage share, where `housing_file` points — `/share/herpkeeper/housing.yaml` by default — and press **Read it from the share**. Only the share is mounted into the add-on, so that path has to start with `/share`; a path under the Home Assistant configuration folder is invisible to it.

Reading the same description again changes nothing, so a correction is made in the file and read in once more.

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

## Options

| Option | Meaning |
|---|---|
| `language` | `auto`, `cs` or `en` |
| `timezone` | Empty = Home Assistant time zone |
| `currency` | ISO 4217 code, e.g. `CZK`, `EUR` |
| `media_path` | Folder for photos and documents |
| `backup_path` | Folder for nightly database backups |
| `housing_file` | Where the housing description is read from |
| `backup_keep_days` | How long backups are kept |
| `notify_service` | Notify service for reminders, empty = in-app only |
| `cricket_max_age_days` | Warning threshold for stored cricket batches |

## Safety

HerpKeeper is a record-keeping tool. Heating must be controlled by a hardware thermostat with a thermal cut-off; Home Assistant should only supervise it. Never rely on this add-on to keep animals safe.
