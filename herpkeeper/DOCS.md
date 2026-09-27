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

## Options

| Option | Meaning |
|---|---|
| `language` | `auto`, `cs` or `en` |
| `timezone` | Empty = Home Assistant time zone |
| `currency` | ISO 4217 code, e.g. `CZK`, `EUR` |
| `media_path` | Folder for photos and documents |
| `backup_path` | Folder for nightly database backups |
| `backup_keep_days` | How long backups are kept |
| `notify_service` | Notify service for reminders, empty = in-app only |
| `cricket_max_age_days` | Warning threshold for stored cricket batches |

## Safety

HerpKeeper is a record-keeping tool. Heating must be controlled by a hardware thermostat with a thermal cut-off; Home Assistant should only supervise it. Never rely on this add-on to keep animals safe.
