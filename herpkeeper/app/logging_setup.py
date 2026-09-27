"""Structured logging with per-request context."""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from typing import Any, Final

from app.settings import get_settings

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
user_var: ContextVar[str] = ContextVar("user", default="-")
path_var: ContextVar[str] = ContextVar("path", default="-")

_CONTEXT_FIELDS: Final[tuple[tuple[str, ContextVar[str]], ...]] = (
    ("request_id", request_id_var),
    ("user", user_var),
    ("path", path_var),
)

_RESERVED: Final[frozenset[str]] = frozenset(
    logging.LogRecord("", 0, "", 0, "", None, None).__dict__
)


def _extras(record: logging.LogRecord) -> dict[str, Any]:
    return {
        key: value
        for key, value in record.__dict__.items()
        if key not in _RESERVED and key not in {"message", "asctime", "taskName"}
    }


class ContextFilter(logging.Filter):
    """Attach the current request context to every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Always keep the record, after adding the context fields."""
        for name, variable in _CONTEXT_FIELDS:
            if not hasattr(record, name):
                setattr(record, name, variable.get())
        return True


class TextFormatter(logging.Formatter):
    """Human readable lines with the context appended as key=value pairs."""

    def format(self, record: logging.LogRecord) -> str:
        """Render the record as a single line."""
        base = (
            f"{self.formatTime(record, '%Y-%m-%dT%H:%M:%S%z')} "
            f"{record.levelname:<8} {record.name}: {record.getMessage()}"
        )
        fields = {name: getattr(record, name, "-") for name, _ in _CONTEXT_FIELDS}
        fields.update(_extras(record))
        rendered = " ".join(
            f"{key}={value}" for key, value in fields.items() if value not in {"-", None}
        )
        line = f"{base} {rendered}".rstrip()
        if record.exc_info:
            line = f"{line}\n{self.formatException(record.exc_info)}"
        return line


class JsonFormatter(logging.Formatter):
    """One JSON object per line, for log shipping."""

    def format(self, record: logging.LogRecord) -> str:
        """Render the record as a JSON object."""
        payload: dict[str, Any] = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        payload.update({name: getattr(record, name, None) for name, _ in _CONTEXT_FIELDS})
        payload.update(_extras(record))
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging() -> None:
    """Install the formatter and level chosen in the add-on options."""
    settings = get_settings()
    level = logging.getLevelNamesMapping().get(settings.log_level.upper(), logging.INFO)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if settings.log_format == "json" else TextFormatter())
    handler.addFilter(ContextFilter())

    root = logging.getLogger()
    for existing in list(root.handlers):
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(level)

    logging.getLogger("uvicorn.access").handlers = []
    logging.getLogger("uvicorn.access").propagate = True
    logging.getLogger("uvicorn.error").handlers = []
    logging.getLogger("uvicorn.error").propagate = True
