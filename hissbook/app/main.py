"""FastAPI application for the HissBook Home Assistant add-on."""

from __future__ import annotations

import logging
import mimetypes
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import __version__, scheduler
from app.adopt import adopt_previous, sources_for
from app.catalogue_source import ASSETS_DIR
from app.db import session_scope
from app.errors import register_error_handlers
from app.i18n import load_catalogues
from app.ingress import CsrfMiddleware, IngressMiddleware
from app.logging_setup import configure_logging
from app.migrate import upgrade_to_head
from app.routers import animals as animals_router
from app.routers import breeder as breeder_router
from app.routers import breeding as breeding_router
from app.routers import cabinet_edit as cabinet_edit_router
from app.routers import catalogue as catalogue_router
from app.routers import circuits as circuits_router
from app.routers import codes as codes_router
from app.routers import costs as costs_router
from app.routers import data as data_router
from app.routers import events as events_router
from app.routers import feeders as feeders_router
from app.routers import genes as genes_router
from app.routers import genetics as genetics_router
from app.routers import health as health_router
from app.routers import home as home_router
from app.routers import housing as housing_router
from app.routers import housing_wizard as housing_wizard_router
from app.routers import look as look_router
from app.routers import media as media_router
from app.routers import mixes as mixes_router
from app.routers import moves as moves_router
from app.routers import papers as papers_router
from app.routers import places as places_router
from app.routers import plants as plants_router
from app.routers import rack_edit as rack_edit_router
from app.routers import reminders as reminders_router
from app.routers import salad as salad_router
from app.routers import sales as sales_router
from app.routers import shell as shell_router
from app.routers import shop as shop_router
from app.routers import summaries as summaries_router
from app.routers import supplement_cards as supplement_cards_router
from app.routers import upkeep as upkeep_router
from app.routers import wishlist as wishlist_router
from app.seeding import load_seed
from app.settings import get_settings
from app.templating import STATIC_DIR, build_templates

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)

# The slim base image has no /etc/mime.types, and the Python it runs does not
# map .webp or .woff2 on its own, so the species pictures and the typefaces
# went out as octet-stream.
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("font/woff2", ".woff2")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Bring the database up to date, seed it, and start the nightly backup."""
    load_catalogues()
    adopt_previous(get_settings().database_path, sources_for(get_settings().restore_from))
    upgrade_to_head()
    with session_scope() as session:
        load_seed(session)
    settings = get_settings()
    _LOGGER.info(
        "HissBook %s started",
        __version__,
        extra={"language": settings.language, "dev_mode": settings.dev_mode},
    )
    background = scheduler.start_all() if settings.scheduled_backup else None
    try:
        yield
    finally:
        await scheduler.stop_all(background)


def create_app() -> FastAPI:
    """Build the FastAPI application."""
    configure_logging()
    settings = get_settings()

    application = FastAPI(
        title="HissBook",
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs" if settings.dev_mode else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.dev_mode else None,
    )

    templates = build_templates()
    application.state.templates = templates
    application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    # The catalogue's own pictures, served from its folder rather than copied
    # into the add-on's static files.
    application.mount(
        "/catalogue-assets", StaticFiles(directory=ASSETS_DIR), name="catalogue_asset"
    )

    # Added last runs first: the ingress middleware establishes the prefix,
    # the language and the caller identity before CSRF inspects the request.
    application.add_middleware(CsrfMiddleware)
    application.add_middleware(IngressMiddleware)

    register_error_handlers(application, templates)
    application.include_router(animals_router.router)
    application.include_router(salad_router.router)
    application.include_router(health_router.router)
    application.include_router(wishlist_router.router)
    application.include_router(housing_wizard_router.router)
    application.include_router(housing_router.router)
    application.include_router(events_router.router)
    application.include_router(genetics_router.router)
    application.include_router(breeding_router.router)
    application.include_router(media_router.router)
    application.include_router(moves_router.router)
    application.include_router(codes_router.router)
    application.include_router(costs_router.router)
    application.include_router(shop_router.router)
    application.include_router(breeder_router.router)
    application.include_router(papers_router.router)
    application.include_router(data_router.router)
    application.include_router(places_router.router)
    application.include_router(circuits_router.router)
    application.include_router(rack_edit_router.router)
    application.include_router(cabinet_edit_router.router)
    application.include_router(upkeep_router.router)
    application.include_router(reminders_router.router)
    application.include_router(sales_router.router)
    application.include_router(feeders_router.router)
    application.include_router(shell_router.router)
    application.include_router(look_router.router)
    # Before the catalogue: its /catalogue/{species_id} would otherwise answer
    # /catalogue/plants, and refuse it for not being a number.
    application.include_router(plants_router.router)
    application.include_router(genes_router.router)
    application.include_router(mixes_router.router)
    application.include_router(supplement_cards_router.router)
    application.include_router(summaries_router.router)
    application.include_router(catalogue_router.router)

    application.include_router(home_router.router)

    return application


app: Final[FastAPI] = create_app()
