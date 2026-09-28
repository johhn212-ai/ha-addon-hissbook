"""Middleware for Home Assistant ingress: path prefix, access control, identity, CSRF."""

from __future__ import annotations

import logging
import secrets
import time
from http import HTTPStatus
from typing import Final
from urllib.parse import parse_qsl
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.i18n import negotiate_language, set_language
from app.logging_setup import path_var, request_id_var, user_var
from app.settings import get_settings

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

INGRESS_PATH_HEADER: Final[str] = "x-ingress-path"
USER_DISPLAY_NAME_HEADER: Final[str] = "x-remote-user-display-name"
USER_NAME_HEADER: Final[str] = "x-remote-user-name"

CSRF_COOKIE: Final[str] = "herpkeeper_csrf"
CSRF_HEADER: Final[str] = "x-csrf-token"
CSRF_FIELD: Final[str] = "csrf_token"
SAFE_METHODS: Final[frozenset[str]] = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})
FORM_CONTENT_TYPE: Final[str] = "application/x-www-form-urlencoded"
MULTIPART_CONTENT_TYPE: Final[str] = "multipart/form-data"
# A token is a short hex string; a form that carries a file is read only far
# enough to find it, never in full.
MAX_TOKEN_SCAN: Final[int] = 8 * 1024
LOOPBACK_ADDRESSES: Final[frozenset[str]] = frozenset({"127.0.0.1", "::1"})


def _token_in_multipart(body: bytes) -> str:
    """Find the token in a form that also carries a file.

    A file upload cannot be parsed with parse_qsl, and parsing the whole
    multipart body here would mean reading an upload twice: once to guard the
    request and once to use it. The token is a short field, so only the head of
    the body is searched for it.
    """
    head = body[:MAX_TOKEN_SCAN].decode("utf-8", errors="replace")
    marker = f'name="{CSRF_FIELD}"'
    start = head.find(marker)
    if start < 0:
        return ""
    # The value follows the blank line that closes this part's headers.
    blank = head.find("\r\n\r\n", start)
    if blank < 0:
        return ""
    value = head[blank + 4 :]
    end = value.find("\r\n")
    return value[:end].strip() if end >= 0 else value.strip()


async def _read_head(receive: Receive, limit: int | None) -> tuple[bytes, bool]:
    """Read the start of the body, returning it and whether more is still to come."""
    chunks: list[bytes] = []
    read = 0
    more_body = True
    while more_body and (limit is None or read < limit):
        message = await receive()
        if message["type"] != "http.request":
            more_body = False
            break
        chunk = message.get("body", b"")
        chunks.append(chunk)
        read += len(chunk)
        more_body = message.get("more_body", False)
    return b"".join(chunks), more_body


def _resume(head: bytes, pending: bool, receive: Receive) -> Receive:
    """Return a channel that hands over what was read, then the rest of the stream."""
    handed = False

    async def resume() -> Message:
        nonlocal handed
        if handed:
            return await receive()
        handed = True
        return {"type": "http.request", "body": head, "more_body": pending}

    return resume


class IngressMiddleware:
    """Apply the ingress path prefix, the access control list and the caller identity.

    The Supervisor is the only client allowed to reach the add-on. The check uses
    the real peer address, which is why uvicorn does not run with ``--proxy-headers``:
    the Supervisor forwards the browser address in ``X-Forwarded-For``, and trusting
    that header would replace the peer address and defeat the check.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Handle one ASGI event stream."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        settings = get_settings()
        request = Request(scope)

        peer = request.client.host if request.client else ""
        allowed = {settings.ingress_client_ip} | LOOPBACK_ADDRESSES
        if not settings.dev_mode and peer not in allowed:
            _LOGGER.warning("Rejected request from %s", peer or "an unknown address")
            response = PlainTextResponse("Forbidden", status_code=HTTPStatus.FORBIDDEN)
            await response(scope, receive, send)
            return

        prefix = request.headers.get(INGRESS_PATH_HEADER, "").rstrip("/")
        if prefix and not scope["path"].startswith(prefix):
            # The ASGI specification requires the path to include the root path,
            # and the Supervisor strips the ingress prefix before forwarding.
            # Setting only root_path makes Starlette compute the wrong path for
            # mounted applications, which is how static files end up as 404.
            scope["root_path"] = prefix
            scope["path"] = prefix + scope["path"]
            raw_path = scope.get("raw_path")
            if raw_path is not None:
                scope["raw_path"] = prefix.encode() + raw_path

        user = (
            request.headers.get(USER_DISPLAY_NAME_HEADER)
            or request.headers.get(USER_NAME_HEADER)
            or ""
        ).strip()
        language = negotiate_language(request.headers.get("accept-language"))

        state = scope.setdefault("state", {})
        state["user"] = user
        state["language"] = language

        set_language(language)
        request_token = request_id_var.set(uuid4().hex[:12])
        user_token = user_var.set(user or "-")
        path_token = path_var.set(scope.get("path", "-"))
        started = time.perf_counter()

        status_holder: dict[str, int] = {}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            _LOGGER.info(
                "%s %s",
                scope.get("method", "-"),
                scope.get("path", "-"),
                extra={
                    "status": status_holder.get("status", 0),
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
            path_var.reset(path_token)
            user_var.reset(user_token)
            request_id_var.reset(request_token)


class CsrfMiddleware:
    """Double submit cookie protection for every state changing request.

    The token is issued in a ``SameSite=Strict`` cookie and echoed back either in
    the ``X-CSRF-Token`` header, which HTMX sends, or in a form field. Form bodies
    are buffered and replayed so the route still receives them.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Handle one ASGI event stream."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        cookie_token = request.cookies.get(CSRF_COOKIE) or ""
        token = cookie_token or secrets.token_urlsafe(32)
        issue_cookie = not cookie_token

        state = scope.setdefault("state", {})
        state["csrf_token"] = token

        if request.method.upper() not in SAFE_METHODS:
            receive, submitted = await self._read_submitted_token(request, receive)
            if not cookie_token or not secrets.compare_digest(submitted, cookie_token):
                _LOGGER.warning(
                    "Rejected %s %s: CSRF token mismatch", request.method, scope.get("path")
                )
                response = PlainTextResponse("Forbidden", status_code=HTTPStatus.FORBIDDEN)
                await response(scope, receive, send)
                return

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start" and issue_cookie:
                headers = MutableHeaders(scope=message)
                headers.append(
                    "set-cookie",
                    f"{CSRF_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict",
                )
            await send(message)

        await self.app(scope, receive, send_wrapper)

    async def _read_submitted_token(
        self, request: Request, receive: Receive
    ) -> tuple[Receive, str]:
        """Return the original receive channel and the token the client submitted."""
        header_token = request.headers.get(CSRF_HEADER)
        if header_token:
            return receive, header_token

        content_type = request.headers.get("content-type", "")
        multipart = content_type.startswith(MULTIPART_CONTENT_TYPE)
        if not multipart and not content_type.startswith(FORM_CONTENT_TYPE):
            return receive, ""

        # A form that carries a file is read only as far as the token: the rest
        # of a fifteen megabyte upload stays in the stream, where Starlette
        # spools it to disk instead of holding it in the memory of whatever the
        # add-on is running on. A form without a file has no such body.
        limit = MAX_TOKEN_SCAN if multipart else None
        head, pending = await _read_head(receive, limit)
        resume = _resume(head, pending, receive)

        if multipart:
            return resume, _token_in_multipart(head)
        fields = dict(parse_qsl(head.decode("utf-8", errors="replace")))
        return resume, fields.get(CSRF_FIELD, "")
