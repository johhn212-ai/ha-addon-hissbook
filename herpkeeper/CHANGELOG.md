# Changelog

## 0.0.5

- The add-on now has a database. It is created on first start, brought up to
  date on every start, and lives in the add-on data directory so Home Assistant
  backs it up with everything else.
- The full record structure is in place: animals with their genetics and their
  parents, events, enclosures, pairings, clutches, sales, documents, reminders,
  expenses and the feeder colonies with their stock movements.
- Ball pythons, bearded dragons and leopard tortoises ship as known species,
  together with the ball python gene list, the gene complexes, and the pairs
  the hobby knows under their own name such as BEL, Ivory and Highway. The
  reference data is stored in editable YAML and reapplying it changes nothing,
  so an update never duplicates or overwrites what is already there.
- Money is stored exactly rather than as a binary float, and every timestamp is
  stored in UTC and read back with its time zone attached.

## 0.0.4

- Fixed the stylesheet and every other asset returning 404 behind the ingress
  panel, which made the panel render unstyled. The ingress prefix is now added
  back to the request path, as the ASGI specification requires, so mounted
  applications resolve their own paths correctly.

## 0.0.3

- The panel is served through Home Assistant ingress: every link and stylesheet
  now carries the ingress path prefix, so the add-on works inside the sidebar
  and in the companion app.
- Only the Supervisor may reach the add-on. Requests from any other address are
  refused, and the check uses the real peer address rather than a forwarded
  header that a caller could set.
- The signed-in Home Assistant user is read from the ingress headers and shown
  in the header bar; it will be recorded on every entry from the next task on.
- Every state changing request needs a CSRF token, issued in a SameSite cookie
  and echoed back in a header or a form field.
- Errors return a translated page, or an inline fragment for HTMX requests, or
  JSON for API clients. Tracebacks stay in the log.
- Logs are structured: every line carries a request id, the user and the path,
  as readable text or as JSON.
- Czech and English are both available. The language follows the add-on option,
  or the browser when the option is left on `auto`. Dates, numbers and amounts
  follow the language, the configured time zone and the configured currency.
- Options are read from the Supervisor and can be overridden for development
  with `HERPKEEPER_`-prefixed environment variables.

## 0.0.2

- The add-on now ships the application itself: a FastAPI service on the ingress
  port with a health endpoint and the panel shell.
- Pinned the base image to `python:3.12-slim-bookworm` directly in the
  Dockerfile. The Supervisor replaced the base image declared in `build.yaml`
  with its own Alpine base, where `apt-get` does not exist, so the image failed
  to build.
- Removed `build.yaml`. The base image is no longer overridable from outside the
  Dockerfile, which keeps the local, CI and Home Assistant builds identical.

## 0.0.1

- Repository skeleton: add-on configuration, option translations (en, cs), documentation. The application itself is not included yet.
