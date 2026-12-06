"""Jinja2 environment wired to the translation catalogues and the ingress prefix."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Final

from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader, select_autoescape
from starlette.requests import Request
from starlette.routing import NoMatchFound

from app import __version__, badges, branding, catalogue_source
from app.enums import (
    PLANT_GROUPS,
    ColonyChoreKind,
    ColonyKind,
    DocumentKind,
    FoodGroup,
    LengthMeasure,
    PlantVerdict,
    PreyState,
    StockReason,
    SubstrateRating,
    SupplementKind,
)
from app.events import RETAINED_PARTS
from app.gene_cards import inheritance_label
from app.genotype_issues import issue_confidence_label, issue_kind_label, issue_sex_label
from app.i18n import (
    DEFAULT_LANGUAGE,
    format_date,
    format_datetime,
    format_day,
    format_decimal,
    format_money,
    gettext,
    local_text,
    ngettext,
)
from app.ingress import INGRESS_PATH_HEADER
from app.labels import (
    activity_label,
    brumation_label,
    care_section_label,
    circuit_kind_label,
    cites_label,
    colony_chore_label,
    colony_kind_label,
    compartment_kind_label,
    diet_role_label,
    document_kind_label,
    enclosure_kind_label,
    entity_role_label,
    entity_scope_label,
    eu_annex_label,
    event_type_label,
    expense_category_label,
    experience_label,
    feed_phase_label,
    feeder_care_section_label,
    feeder_kind_label,
    food_group_label,
    length_measure_label,
    maintenance_action_label,
    maintenance_kind_label,
    origin_label,
    pairing_event_label,
    pairing_status_label,
    placement_reason_label,
    plant_verdict_label,
    precision_label,
    prey_state_label,
    record_source_label,
    sale_channel_label,
    season_label,
    sex_label,
    shed_part_label,
    species_group_label,
    species_groups_label,
    status_label,
    stock_reason_label,
    substrate_rating_label,
    supplement_advice_label,
    supplement_kind_label,
    supplement_topic_label,
    uvb_label,
    wish_kind_label,
    wish_note_kind_label,
    wish_offer_status_label,
    wish_priority_label,
    wish_status_label,
    zygosity_label,
)
from app.look import for_request as look_for
from app.media import FULL_EDGE_PX, MAX_BYTES
from app.navigation import section_for, tab_for
from app.settings import get_settings
from app.tags import tag_url
from app.units import millimetres, plain_span, range_label, tenths
from app.wishlist import currencies as price_currencies
from app.wishlist import home_currency

TEMPLATES_DIR: Final[Path] = Path(__file__).parent / "templates"
STATIC_DIR: Final[Path] = Path(__file__).parent / "static"


def home_dashboard(request: Request) -> str | None:
    """Return the Home Assistant path the way back leads to, or None outside Home Assistant.

    Only a page served through ingress sits inside the Home Assistant frontend;
    opened on its own (development, a direct port) there is nothing to go back to.
    """
    if not request.headers.get(INGRESS_PATH_HEADER):
        return None
    return get_settings().dashboard_path or "/"


def _request_context(request: Request) -> dict[str, Any]:
    """Expose the per-request values every template needs."""
    state: dict[str, Any] = request.scope.get("state", {})

    def path(name: str, **params: str | int) -> str:
        return request.url_for(name, **params).path

    def static(filename: str) -> str:
        # The version in the address: a browser, and above all the Home
        # Assistant app on a phone, keeps a stylesheet or a script it has once
        # fetched, and after an update would draw the new pages with the old
        # one. A new version is a new address, so it is fetched again.
        return f"{request.url_for('static', path=filename).path}?v={__version__}"

    def logo_url(size: int = 320) -> str:
        brand = branding.current()
        return f"{request.url_for('breeder_logo_png').path}?size={size}&v={brand.version}"

    def catalogue_asset(filename: str) -> str:
        return request.url_for("catalogue_asset", path=filename).path

    route = request.scope.get("route")
    section = section_for(getattr(route, "path", None))
    # The address of this very page, built the way every link is, so a menu
    # entry can tell "this page" from "the part of the panel this page is in".
    here = None
    route_name = getattr(route, "name", None)
    if route_name:
        try:
            here = request.url_for(route_name, **request.path_params).path
        except NoMatchFound:
            here = None

    return {
        "section": section,
        "tab": tab_for(section),
        "here": here,
        "lang": state.get("language", DEFAULT_LANGUAGE),
        # Palette, theme and density: the options', or this browser's own.
        "look": look_for(request),
        "user": state.get("user") or "",
        # The way back to Home Assistant's dashboard; None outside ingress.
        "home_dashboard": home_dashboard(request),
        "csrf_token": state.get("csrf_token", ""),
        "version": __version__,
        "path": path,
        "static": static,
        "catalogue_asset": catalogue_asset,
        # Called by the menu, so a page without one never counts anything.
        "badges": badges.current,
        # Who keeps the collection: the name and the logo in the menu and on
        # every printed page. Read once and kept until it is saved again.
        "brand": branding.current(),
        "logo_url": logo_url,
    }


def build_templates() -> Jinja2Templates:
    """Return the template renderer used by every route."""
    environment = Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=select_autoescape(("html", "xml")),
        extensions=["jinja2.ext.i18n"],
        trim_blocks=True,
        lstrip_blocks=True,
        auto_reload=False,
    )
    environment.install_gettext_callables(gettext, ngettext, newstyle=True)
    environment.globals.update(
        format_date=format_date,
        format_datetime=format_datetime,
        format_day=format_day,
        format_decimal=format_decimal,
        format_money=format_money,
        status_label=status_label,
        sex_label=sex_label,
        origin_label=origin_label,
        pairing_status_label=pairing_status_label,
        pairing_event_label=pairing_event_label,
        precision_label=precision_label,
        zygosity_label=zygosity_label,
        enclosure_kind_label=enclosure_kind_label,
        compartment_kind_label=compartment_kind_label,
        entity_role_label=entity_role_label,
        entity_scope_label=entity_scope_label,
        circuit_kind_label=circuit_kind_label,
        maintenance_kind_label=maintenance_kind_label,
        maintenance_action_label=maintenance_action_label,
        placement_reason_label=placement_reason_label,
        season_label=season_label,
        sale_channel_label=sale_channel_label,
        event_type_label=event_type_label,
        expense_category_label=expense_category_label,
        colony_kind_label=colony_kind_label,
        stock_reason_label=stock_reason_label,
        colony_chore_label=colony_chore_label,
        colony_chore_kinds=list(ColonyChoreKind),
        colony_kinds=list(ColonyKind),
        stock_reasons=list(StockReason),
        local_text=local_text,
        prey_state_label=prey_state_label,
        length_measure_label=length_measure_label,
        feed_phase_label=feed_phase_label,
        shed_part_label=shed_part_label,
        wish_kind_label=wish_kind_label,
        wish_priority_label=wish_priority_label,
        wish_note_kind_label=wish_note_kind_label,
        wish_offer_status_label=wish_offer_status_label,
        wish_status_label=wish_status_label,
        shed_parts=RETAINED_PARTS,
        supplement_kind_label=supplement_kind_label,
        document_kind_label=document_kind_label,
        length_measures=list(LengthMeasure),
        tag_url=tag_url,
        home_currency=home_currency,
        price_currencies=price_currencies,
        food_group_values=frozenset(group.value for group in FoodGroup),
        prey_states=list(PreyState),
        supplement_kinds=list(SupplementKind),
        photo_kinds=[DocumentKind.PHOTO],
        paper_kinds=[kind for kind in DocumentKind if kind is not DocumentKind.PHOTO],
        full_edge_px=FULL_EDGE_PX,
        max_upload_mb=MAX_BYTES // (1024 * 1024),
        issue_kind_label=issue_kind_label,
        issue_confidence_label=issue_confidence_label,
        issue_sex_label=issue_sex_label,
        inheritance_label=inheritance_label,
        tenths=tenths,
        range_label=range_label,
        plain_span=plain_span,
        catalogue_version=catalogue_source.version,
        millimetres=millimetres,
        species_group_label=species_group_label,
        species_groups_label=species_groups_label,
        activity_label=activity_label,
        uvb_label=uvb_label,
        brumation_label=brumation_label,
        experience_label=experience_label,
        cites_label=cites_label,
        eu_annex_label=eu_annex_label,
        record_source_label=record_source_label,
        care_section_label=care_section_label,
        feeder_kind_label=feeder_kind_label,
        feeder_care_section_label=feeder_care_section_label,
        food_group_label=food_group_label,
        diet_role_label=diet_role_label,
        substrate_rating_label=substrate_rating_label,
        supplement_topic_label=supplement_topic_label,
        supplement_advice_label=supplement_advice_label,
        substrate_ratings=list(SubstrateRating),
        plant_verdict_label=plant_verdict_label,
        plant_verdicts=list(PlantVerdict),
        plant_groups=list(PLANT_GROUPS),
    )
    return Jinja2Templates(env=environment, context_processors=[_request_context])
