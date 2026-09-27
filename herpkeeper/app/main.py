"""FastAPI application for the HerpKeeper Home Assistant add-on."""

from __future__ import annotations

import logging
import os
from typing import Final

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app import __version__

_LOGGER: Final[logging.Logger] = logging.getLogger("herpkeeper")

DEV_MODE: Final[bool] = os.environ.get("DEV_MODE", "") == "1"

_PANEL_HTML: Final[str] = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HerpKeeper</title>
<style>
:root {{ color-scheme: light dark; }}
body {{
  margin: 0;
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}}
main {{ text-align: center; }}
h1 {{ margin: 0; font-size: 2rem; font-weight: 600; }}
p {{ margin: 0.5rem 0 0; opacity: 0.65; font-variant-numeric: tabular-nums; }}
</style>
</head>
<body>
<main>
<h1>HerpKeeper</h1>
<p>{version}</p>
</main>
</body>
</html>
"""


class HealthResponse(BaseModel):
    """Body returned by the health endpoint."""

    status: str
    version: str


def configure_logging() -> None:
    """Configure the root logger once, honouring the LOG_LEVEL environment variable."""
    level_name = os.environ.get("LOG_LEVEL", "INFO").upper()
    level = logging.getLevelNamesMapping().get(level_name, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )


def create_app() -> FastAPI:
    """Build the FastAPI application."""
    configure_logging()
    application = FastAPI(
        title="HerpKeeper",
        version=__version__,
        docs_url="/docs" if DEV_MODE else None,
        redoc_url=None,
        openapi_url="/openapi.json" if DEV_MODE else None,
    )

    @application.get("/health", response_model=HealthResponse, tags=["system"])
    async def health() -> HealthResponse:
        """Report that the process is up; used by Docker and Home Assistant."""
        return HealthResponse(status="ok", version=__version__)

    @application.get("/", response_class=HTMLResponse, include_in_schema=False)
    async def index() -> HTMLResponse:
        """Serve the add-on panel shell."""
        return HTMLResponse(_PANEL_HTML.format(version=__version__))

    _LOGGER.info("HerpKeeper %s started (dev_mode=%s)", __version__, DEV_MODE)
    return application


app: Final[FastAPI] = create_app()
