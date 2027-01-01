"""The one job that has to happen whether or not anybody opens the panel.

There is a single worker by design, so the schedule lives in the same process
as the screens: an asyncio task that sleeps until the next run, does the work,
and sleeps again. No cron, no second container, nothing to keep in step.

The time is local time, and local time is the interesting part. Between March
and October the clocks move, and a job at half past two either happens twice or
not at all if it is worked out in UTC and hoped for the best. Each run is
therefore computed from the local wall clock, converted at the moment of
sleeping, so the backup happens once on the night the clocks change too.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, time, timedelta
from typing import Final
from zoneinfo import ZoneInfo

from app import assist_listener, ha_export, notify, reminders, tag_listener
from app.backup import run_and_record
from app.db import session_scope
from app.ha_client import CACHE_FOR, get_client
from app.i18n import get_timezone, set_language
from app.settings import get_settings

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

BACKUP_AT: Final[time] = time(hour=2, minute=30)
# After a failure the next attempt is the next night; nothing is gained by
# hammering a NAS that is switched off.
MAX_SLEEP: Final[float] = 6 * 60 * 60


def next_run(after: datetime, at: time, zone: ZoneInfo) -> datetime:
    """Return the next moment the clock in the hall shows this time.

    Both awkward nights are handled the way a person would: on the night an
    hour disappears the job runs at the first moment that exists after it, and
    on the night an hour happens twice it runs once, on the first pass.
    """
    local = after.astimezone(zone)
    candidate = local.replace(hour=at.hour, minute=at.minute, second=0, microsecond=0, fold=0)
    if candidate <= local:
        candidate = (candidate + timedelta(days=1)).replace(
            hour=at.hour, minute=at.minute, second=0, microsecond=0, fold=0
        )
    # A time that does not exist on this date is shifted forward by the gap;
    # astimezone round trip is what reveals it.
    as_utc = candidate.astimezone(UTC)
    if as_utc.astimezone(zone).hour != at.hour:
        candidate = (candidate + timedelta(hours=1)).astimezone(zone)
    return candidate.astimezone(UTC)


async def _sleep_until(moment: datetime) -> None:
    """Wait for a moment, in steps, so a long wait survives a clock change."""
    while True:
        remaining = (moment - datetime.now(UTC)).total_seconds()
        if remaining <= 0:
            return
        await asyncio.sleep(min(remaining, MAX_SLEEP))


async def watch_home_assistant(client: object | None = None) -> None:
    """Keep the readings in memory fresh, so no screen has to wait for them."""
    source = client or get_client()
    if not source.configured:  # type: ignore[attr-defined]
        _LOGGER.info("No Home Assistant token: readings stay empty")
        return
    while True:
        try:
            await asyncio.to_thread(source.refresh)  # type: ignore[attr-defined]
        except asyncio.CancelledError:
            raise
        except Exception:
            _LOGGER.exception("Reading Home Assistant raised; carrying on")
        await asyncio.sleep(CACHE_FOR.total_seconds())


async def nightly_backup(job: Callable[[], object] | None = None) -> None:
    """Run the backup every night, for as long as the add-on is up."""
    work = job or run_and_record
    while True:
        zone = get_timezone()
        moment = next_run(datetime.now(UTC), BACKUP_AT, zone)
        _LOGGER.info("Next backup at %s", moment.astimezone(zone).isoformat(timespec="minutes"))
        await _sleep_until(moment)
        try:
            await asyncio.to_thread(work)
        except asyncio.CancelledError:
            raise
        except Exception:
            _LOGGER.exception("The nightly backup raised; carrying on")


# Reminders are looked at every few minutes: a reminder set for 10:30 goes
# within five minutes of it, and nothing heavier than a few queries runs.
REMINDERS_EVERY: Final[float] = 5 * 60


def dispatch_reminders() -> None:
    """Send the reminders that are due, in the language the keeper reads."""
    if not notify.configured():
        return
    set_language(notify.language())
    with session_scope() as session:
        reminders.dispatch(session)


async def send_reminders(job: Callable[[], object] | None = None) -> None:
    """Look for reminders to send every few minutes, for as long as the add-on is up."""
    work = job or dispatch_reminders
    while True:
        try:
            await asyncio.to_thread(work)
        except asyncio.CancelledError:
            raise
        except Exception:
            _LOGGER.exception("Sending reminders raised; carrying on")
        await asyncio.sleep(REMINDERS_EVERY)


def start(loop_job: Callable[[], Awaitable[None]] | None = None) -> asyncio.Task[None]:
    """Start the background schedule and return its task."""
    coroutine = loop_job() if loop_job else nightly_backup()
    return asyncio.create_task(coroutine, name="herpkeeper-schedule")


def start_all() -> list[asyncio.Task[None]]:
    """Start everything that has to run without anybody opening a screen."""
    return [
        asyncio.create_task(nightly_backup(), name="herpkeeper-backup"),
        asyncio.create_task(watch_home_assistant(), name="herpkeeper-readings"),
        asyncio.create_task(send_reminders(), name="herpkeeper-reminders"),
        *(
            [asyncio.create_task(tag_listener.run(), name="herpkeeper-tags")]
            if get_settings().tag_scans
            else []
        ),
        *(
            [asyncio.create_task(assist_listener.run(), name="hissbook-requests")]
            if get_settings().ha_requests
            else []
        ),
        *(
            [asyncio.create_task(ha_export.run(), name="herpkeeper-entities")]
            if get_settings().ha_entities
            else []
        ),
    ]


async def stop(task: asyncio.Task[None] | None) -> None:
    """Stop the background schedule, waiting for it to notice."""
    if task is None:
        return
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


async def stop_all(tasks: list[asyncio.Task[None]] | None) -> None:
    """Stop everything that was started, waiting for each to notice."""
    for task in tasks or []:
        await stop(task)
