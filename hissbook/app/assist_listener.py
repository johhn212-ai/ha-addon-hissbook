"""The line to Home Assistant that ``app.assist`` is asked and answers over.

One websocket, subscribed to ``hissbook_request``. Firing an event needs an
administrator in Home Assistant, so only its scripts and automations can ask.
Each answer goes back as ``hissbook_response``, a moment later rather than at
once: a script fires its request first and starts waiting for the answer
second, and an answer faster than that would be missed.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Final

from app import assist
from app.tag_listener import FIRST_PAUSE, LONGEST_PAUSE, _url_and_token

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

REQUEST: Final[str] = "hissbook_request"
RESPONSE: Final[str] = "hissbook_response"
ANSWER_AFTER: Final[float] = 0.15


async def _listen_once(url: str, token: str) -> None:
    from websockets.asyncio.client import connect

    async with connect(url, max_size=1024 * 1024) as socket:
        hello = json.loads(await socket.recv())
        if hello.get("type") != "auth_required":
            raise ConnectionError(str(hello.get("type")))
        await socket.send(json.dumps({"type": "auth", "access_token": token}))
        answer = json.loads(await socket.recv())
        if answer.get("type") != "auth_ok":
            raise PermissionError(str(answer.get("type")))
        await socket.send(json.dumps({"id": 1, "type": "subscribe_events", "event_type": REQUEST}))
        _LOGGER.info("Listening for requests from Home Assistant")
        next_id = 2
        async for raw in socket:
            message = json.loads(raw)
            if message.get("type") == "result" and not message.get("success", True):
                _LOGGER.warning("Home Assistant refused: %s", message.get("error"))
            if message.get("type") != "event":
                continue
            data: Any = (message.get("event") or {}).get("data")
            if not isinstance(data, dict):
                continue
            # One at a time and in order: a yes must not overtake its question.
            said = await asyncio.to_thread(assist.handle, data)
            await asyncio.sleep(ANSWER_AFTER)
            await socket.send(
                json.dumps(
                    {
                        "id": next_id,
                        "type": "fire_event",
                        "event_type": RESPONSE,
                        "event_data": said,
                    }
                )
            )
            next_id += 1


async def run() -> None:
    """Answer Home Assistant's requests for as long as the add-on runs."""
    pause = FIRST_PAUSE
    while True:
        where = _url_and_token()
        if where is None:
            _LOGGER.info("No Home Assistant to take requests from")
            return
        try:
            await _listen_once(*where)
            pause = FIRST_PAUSE
        except asyncio.CancelledError:
            raise
        except PermissionError:
            _LOGGER.warning("Home Assistant refused the token; requests will not be heard")
            return
        except Exception as error:
            _LOGGER.warning("Lost Home Assistant's requests (%s); trying again", error)
        await asyncio.sleep(pause)
        pause = min(pause * 2, LONGEST_PAUSE)


__all__ = ["REQUEST", "RESPONSE", "run"]
