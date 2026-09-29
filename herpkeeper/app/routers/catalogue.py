"""The catalogue: the species the add-on knows, and the sheet for each one.

One screen listing what is kept and what is kept as food, one card per species
carrying everything the add-on knows about it, and the forms that let a keeper
write down a species the add-on has never heard of - which, before this, was
every species but three.
"""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Annotated, Any, Final
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import catalogue_views as views
from app import diet, mixes, plants, substrates, supplement_cards, supplements
from app import species as service
from app import species_forms as forms
from app.db import get_db_session
from app.enums import (
    Activity,
    Brumation,
    CitesAppendix,
    DietRole,
    EuAnnex,
    Experience,
    FeederKind,
    RecordSource,
    SpeciesGroup,
    UvbNeed,
)
from app.i18n import get_language, gettext
from app.models import FeederSpecies, Species, Substrate
from app.seeding import FEEDER_CARE_SECTIONS

router = APIRouter(prefix="/catalogue", tags=["catalogue"])

SessionDep = Annotated[Session, Depends(get_db_session)]

_LOGGER: Final[logging.Logger] = logging.getLogger(__name__)


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _choices() -> dict[str, Any]:
    return {
        "groups": list(SpeciesGroup),
        "activities": list(Activity),
        "uvb_needs": list(UvbNeed),
        "brumations": list(Brumation),
        "experiences": list(Experience),
        "cites_appendices": list(CitesAppendix),
        "eu_annexes": list(EuAnnex),
        "feeder_kinds": list(FeederKind),
        "feeder_groups": forms.FEEDER_GROUPS,
        "diet_roles": list(DietRole),
        "sections": service.CARE_SECTIONS,
        "feeder_sections": FEEDER_CARE_SECTIONS,
    }


def _species_or_404(session: Session, species_id: int) -> Species:
    species = session.get(Species, species_id)
    if species is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return species


def _feeder_or_404(session: Session, species_id: int) -> FeederSpecies:
    species = session.get(FeederSpecies, species_id)
    if species is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return species


def _form_of(species: Species, language: str) -> forms.SpeciesForm:
    """Fill the form from a species already written down."""
    names = species.name_i18n or {}
    document = species.care_i18n or {}
    written = document.get(language) or {}
    lines = [
        f"{entry.get('title', '')} | {entry['url']}" if entry.get("url") else entry.get("title", "")
        for entry in (species.sources or [])
    ]
    return forms.SpeciesForm(
        code=species.code,
        name_cs=names.get("cs", ""),
        name_en=names.get("en", ""),
        latin=species.latin,
        uid_prefix=species.uid_prefix,
        group=species.group,
        feed_interval_juvenile_days=species.feed_interval_juvenile_days,
        feed_interval_adult_days=species.feed_interval_adult_days,
        incubation_temp_c=species.incubation_temp_c,
        incubation_days_min=species.incubation_days_min,
        incubation_days_max=species.incubation_days_max,
        adult_length_mm_min=species.adult_length_mm_min,
        adult_length_mm_max=species.adult_length_mm_max,
        adult_weight_g_min=species.adult_weight_g_min,
        adult_weight_g_max=species.adult_weight_g_max,
        lifespan_years_typical=species.lifespan_years_typical,
        lifespan_years_max=species.lifespan_years_max,
        activity=species.activity,
        uvb=species.uvb,
        uvi_min_tenths=species.uvi_min_tenths,
        uvi_max_tenths=species.uvi_max_tenths,
        sheds=species.sheds,
        brumation=species.brumation,
        experience=species.experience,
        cites=species.cites,
        eu_annex=species.eu_annex,
        care=dict(written),
        sources=list(species.sources or []),
        sources_text="\n".join(lines),
        notes=species.notes or "",
    )


def _taken(session: Session, form: forms.SpeciesForm, species: Species | None) -> None:
    """Refuse a code or a prefix another species already answers to."""
    by_code = session.scalar(select(Species).where(Species.code == form.code))
    if by_code is not None and (species is None or by_code.id != species.id):
        form.errors["code"] = gettext(forms.ERROR_CODE_TAKEN)
    by_prefix = session.scalar(select(Species).where(Species.uid_prefix == form.uid_prefix))
    if by_prefix is not None and (species is None or by_prefix.id != species.id):
        form.errors["uid_prefix"] = gettext(forms.ERROR_PREFIX_TAKEN)


def _sources_text(sources: list[dict[str, str]] | None) -> str:
    """Write sources out as the form edits them: a title, a bar and a link per line."""
    return "\n".join(
        f"{entry.get('title', '')} | {entry['url']}" if entry.get("url") else entry.get("title", "")
        for entry in (sources or [])
    )


def _in_language(stored: dict[str, Any] | None, value: Any, language: str) -> Any:  # noqa: ANN401
    """Put what the form wrote in one language, leaving the other language as it was."""
    document = dict(stored or {})
    if value:
        document[language] = value
    else:
        document.pop(language, None)
    return document or None


def _write_feeder_card(feeder: FeederSpecies, form: forms.FeederSpeciesForm, language: str) -> None:
    """Put the card texts of the form on a feeder, in the language the form was read in."""
    feeder.care_i18n = _in_language(feeder.care_i18n, form.care, language)
    feeder.tips_i18n = _in_language(feeder.tips_i18n, form.tips, language)
    feeder.cautions_i18n = _in_language(feeder.cautions_i18n, form.cautions, language)
    feeder.sources = form.sources or None


def _write(species: Species, form: forms.SpeciesForm, language: str) -> None:
    """Put the form on the species, keeping what the form could not carry.

    The form edits the care sheet in the language the panel is being read in.
    The other language is left exactly as it was, because a Czech keeper
    correcting a Czech paragraph has not said anything about the English one.
    """
    document = dict(species.care_i18n or {})
    if form.care:
        document[language] = form.care
    else:
        document.pop(language, None)

    species.code = form.code
    species.name_i18n = form.name_i18n
    species.latin = form.latin
    species.uid_prefix = form.uid_prefix
    species.group = form.group
    species.feed_interval_juvenile_days = form.feed_interval_juvenile_days or 7
    species.feed_interval_adult_days = form.feed_interval_adult_days or 14
    species.incubation_temp_c = form.incubation_temp_c
    species.incubation_days_min = form.incubation_days_min
    species.incubation_days_max = form.incubation_days_max
    species.adult_length_mm_min = form.adult_length_mm_min
    species.adult_length_mm_max = form.adult_length_mm_max
    species.adult_weight_g_min = form.adult_weight_g_min
    species.adult_weight_g_max = form.adult_weight_g_max
    species.lifespan_years_typical = form.lifespan_years_typical
    species.lifespan_years_max = form.lifespan_years_max
    species.activity = form.activity
    species.uvb = form.uvb
    species.uvi_min_tenths = form.uvi_min_tenths
    species.uvi_max_tenths = form.uvi_max_tenths
    species.sheds = form.sheds
    species.brumation = form.brumation
    species.experience = form.experience
    species.cites = form.cites
    species.eu_annex = form.eu_annex
    species.care_i18n = document or None
    species.sources = form.sources or None
    species.notes = form.notes or None
    service.mark_customised(species)


def _filter_link(request: Request, group: str | None, mine: bool, query: str) -> str:
    """Return the catalogue's address with these filters, and only those set."""
    params = {"group": group or "", "mine": "1" if mine else "", "q": query}
    wanted = {key: value for key, value in params.items() if value}
    target = request.url_for("catalogue_list").path
    return f"{target}?{urlencode(wanted)}#kept" if wanted else f"{target}#kept"


@router.get("", response_class=HTMLResponse, name="catalogue_list")
async def catalogue(request: Request, session: SessionDep) -> Response:
    """Show the kept species, the first part of the catalogue.

    The species are cards to be browsed: narrowed by group, by what the
    keeper actually has now and by a name typed with or without accents. The
    filters are plain links and a plain form, so they work without a script
    and a filtered screen can be bookmarked.
    """
    raw_group = request.query_params.get("group") or ""
    try:
        group = SpeciesGroup(raw_group) if raw_group else None
    except ValueError:
        group = None
    mine = request.query_params.get("mine") == "1"
    query = (request.query_params.get("q") or "").strip()[:64]

    entries = service.listing(session)
    kept = service.kept_counts(session)
    present = [member for member in SpeciesGroup if any(e.species.group is member for e in entries)]
    shown = [
        entry
        for entry in entries
        if (group is None or entry.species.group is group)
        and (not mine or kept.get(entry.species.id))
        and service.matches(entry.species, query)
    ]
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/list.html",
        context={
            "entries": entries,
            "shown": shown,
            "kept": kept,
            "group": group,
            "mine": mine,
            "query": query,
            "group_links": [
                (member, _filter_link(request, member.value, mine, query)) for member in present
            ],
            "all_link": _filter_link(request, None, mine, query),
            "mine_link": _filter_link(request, group.value if group else None, not mine, query),
        },
    )


@router.get("/new", response_class=HTMLResponse, name="catalogue_new")
async def new_species(request: Request) -> Response:
    """Show the empty species form."""
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/form.html",
        context={"form": forms.SpeciesForm(), "species": None, **_choices()},
    )


@router.post("/new", name="catalogue_create")
async def create_species(request: Request, session: SessionDep) -> Response:
    """Write down a species the add-on did not know."""
    language = get_language()
    form = forms.parse_species_form(await request.form(), service.CARE_SECTIONS)
    _taken(session, form, None)
    if not form.valid:
        return _templates(request).TemplateResponse(
            request=request,
            name="catalogue/form.html",
            context={"form": form, "species": None, **_choices()},
            status_code=HTTPStatus.BAD_REQUEST,
        )

    species = Species(
        code=form.code,
        name_i18n=form.name_i18n,
        latin=form.latin,
        uid_prefix=form.uid_prefix,
        feed_interval_juvenile_days=form.feed_interval_juvenile_days or 7,
        feed_interval_adult_days=form.feed_interval_adult_days or 14,
    )
    _write(species, form, language)
    session.add(species)
    session.commit()
    _LOGGER.info("Wrote down the species %s", species.code)
    target = request.url_for("catalogue_species", species_id=species.id).path
    return RedirectResponse(f"{target}?created=1", status_code=HTTPStatus.SEE_OTHER)


@router.get("/feeders/new", response_class=HTMLResponse, name="catalogue_feeder_new")
async def new_feeder(request: Request) -> Response:
    """Show the empty feeder species form."""
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/feeder_form.html",
        context={"form": forms.FeederSpeciesForm(), "feeder": None, **_choices()},
    )


def _feeder_taken(
    session: Session, form: forms.FeederSpeciesForm, feeder: FeederSpecies | None
) -> None:
    found = session.scalar(select(FeederSpecies).where(FeederSpecies.code == form.code))
    if found is not None and (feeder is None or found.id != feeder.id):
        form.errors["code"] = gettext(forms.ERROR_CODE_TAKEN)


@router.post("/feeders/new", name="catalogue_feeder_create")
async def create_feeder(request: Request, session: SessionDep) -> Response:
    """Write down a feeder species the add-on did not know."""
    form = forms.parse_feeder_species_form(await request.form())
    _feeder_taken(session, form, None)
    if not form.valid:
        return _templates(request).TemplateResponse(
            request=request,
            name="catalogue/feeder_form.html",
            context={"form": form, "feeder": None, **_choices()},
            status_code=HTTPStatus.BAD_REQUEST,
        )

    feeder = FeederSpecies(
        code=form.code,
        kind=form.kind,
        name_i18n=form.name_i18n,
        latin=form.latin or None,
        food_group=form.food_group,
    )
    _write_feeder_card(feeder, form, get_language())
    service.mark_customised(feeder)
    session.add(feeder)
    session.commit()
    _LOGGER.info("Wrote down the feeder species %s", feeder.code)
    target = request.url_for("catalogue_feeder", species_id=feeder.id).path
    return RedirectResponse(f"{target}?created=1", status_code=HTTPStatus.SEE_OTHER)


@router.get("/feeders/{species_id}/edit", response_class=HTMLResponse, name="catalogue_feeder_edit")
async def edit_feeder(request: Request, session: SessionDep, species_id: int) -> Response:
    """Show the feeder species form filled in."""
    feeder = _feeder_or_404(session, species_id)
    language = get_language()
    names = feeder.name_i18n or {}
    form = forms.FeederSpeciesForm(
        code=feeder.code,
        name_cs=names.get("cs", ""),
        name_en=names.get("en", ""),
        latin=feeder.latin or "",
        kind=feeder.kind,
        food_group=feeder.food_group,
        care=dict((feeder.care_i18n or {}).get(language) or {}),
        tips_text="\n".join((feeder.tips_i18n or {}).get(language) or []),
        cautions_text="\n".join((feeder.cautions_i18n or {}).get(language) or []),
        sources_text=_sources_text(feeder.sources),
    )
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/feeder_form.html",
        context={"form": form, "feeder": feeder, **_choices()},
    )


@router.post("/feeders/{species_id}/edit", name="catalogue_feeder_save")
async def save_feeder(request: Request, session: SessionDep, species_id: int) -> Response:
    """Save a change to a feeder species.

    How its stock is counted is fixed once it exists, for the reason a colony's
    species is: every movement and every litter written against it was counted
    by the rule it had at the time. The code of a shipped one is fixed too,
    because the seed finds it by that code; renamed, it would be shipped again
    next to itself.
    """
    feeder = _feeder_or_404(session, species_id)
    form = forms.parse_feeder_species_form(await request.form(), require_kind=False)
    form.kind = feeder.kind
    if feeder.source is RecordSource.BUILTIN:
        form.code = feeder.code
        form.errors.pop("code", None)
    _feeder_taken(session, form, feeder)
    if not form.valid:
        return _templates(request).TemplateResponse(
            request=request,
            name="catalogue/feeder_form.html",
            context={"form": form, "feeder": feeder, **_choices()},
            status_code=HTTPStatus.BAD_REQUEST,
        )

    feeder.code = form.code
    feeder.name_i18n = form.name_i18n
    feeder.latin = form.latin or None
    feeder.food_group = form.food_group
    _write_feeder_card(feeder, form, get_language())
    service.mark_customised(feeder)
    session.commit()
    _LOGGER.info("Saved the feeder species %s", feeder.code)
    target = request.url_for("catalogue_feeder", species_id=feeder.id).path
    return RedirectResponse(f"{target}?saved=1", status_code=HTTPStatus.SEE_OTHER)


@router.post("/feeders/{species_id}/delete", name="catalogue_feeder_delete")
async def delete_feeder(request: Request, session: SessionDep, species_id: int) -> Response:
    """Take away a feeder species no colony keeps."""
    feeder = _feeder_or_404(session, species_id)
    if not service.delete_feeder(session, feeder):
        session.rollback()
        raise HTTPException(status_code=HTTPStatus.CONFLICT)
    session.commit()
    _LOGGER.info("Removed the feeder species %s", species_id)
    target = request.url_for("catalogue_feeders").path
    return RedirectResponse(f"{target}?removed=1", status_code=HTTPStatus.SEE_OTHER)


@router.get("/feeders/{species_id}", response_class=HTMLResponse, name="catalogue_feeder")
async def feeder_card(request: Request, session: SessionDep, species_id: int) -> Response:
    """Show everything the add-on knows about one feeder species.

    What it is, how it is kept and bred and fed before it is fed on, what it
    suits, the tips and the cautions, what 100 g of it holds, its sizes with
    their ages, lengths and weights and what is in stock of each now, the
    colonies that keep it, which kept species eat its food group, and the
    sources.
    """
    feeder = _feeder_or_404(session, species_id)
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/feeder.html",
        context={
            "card": views.feeder_card(session, feeder),
            "nutrition_units": dict(views.NUTRITION_UNITS),
            "roles": views.ROLES,
            "created": request.query_params.get("created") == "1",
            "saved": request.query_params.get("saved") == "1",
        },
    )


@router.get("/feeders", response_class=HTMLResponse, name="catalogue_feeders")
async def feeder_list(request: Request, session: SessionDep) -> Response:
    """Show every species kept as food, with its stock, by food group."""
    summaries = views.feeder_summaries(session)
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/feeders.html",
        context={
            "summaries": summaries,
            "shelves": views.feeder_shelves(summaries),
            "removed": request.query_params.get("removed") == "1",
        },
    )


@router.get("/substrates", response_class=HTMLResponse, name="catalogue_substrates")
async def substrate_list(request: Request, session: SessionDep) -> Response:
    """Show every substrate with how the species rate it and where it lies."""
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/substrates.html",
        context={
            "summaries": views.substrate_summaries(session),
            "mixes": mixes.listing(session),
            "ratings": views.RATINGS,
            "removed": request.query_params.get("removed") == "1",
            "removed_mix": request.query_params.get("removed_mix") == "1",
        },
    )


@router.get("/food", response_class=HTMLResponse, name="catalogue_food")
async def food(request: Request, session: SessionDep) -> Response:
    """Show every food group and which species eat it, and what each is given on top."""
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/food.html",
        context={
            "overview": views.food_overview(session),
            "matrix": supplements.matrix(session),
            "shelves": supplement_cards.shelves(session),
            "roles": views.ROLES,
            "plant_groups": views.plant_groups(),
            "removed_product": request.query_params.get("removed_product") == "1",
        },
    )


@router.get("/{species_id}", response_class=HTMLResponse, name="catalogue_species")
async def species_card(request: Request, session: SessionDep, species_id: int) -> Response:
    """Show everything the add-on knows about one species."""
    species = _species_or_404(session, species_id)
    menu = diet.diet_of(session, species)
    plant_verdicts = plants.grouped(session, species)
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/species.html",
        context={
            "entry": service.entry_of(session, species),
            "species": species,
            "diet": menu,
            "substrate_verdicts": substrates.verdicts(session, species),
            "layer": mixes.layer_of(session, species),
            "plant_verdicts": plant_verdicts,
            "supplements": supplements.supplements_of(session, species),
            "products": supplement_cards.for_species(session, species),
            "supplement_edited": supplements.edited,
            # A snake's card has no room for plants; a species whose menu names
            # a plant group, or that has a verdict on a plant, has.
            "eats_plants": bool(plant_verdicts)
            or plants.eats_plants(
                line.food_group for line in menu if line.role is not DietRole.NEVER
            ),
            "care": service.care_of(species, get_language()),
            "climate": service.climate_of(session, species),
            "rules": service.rules_of(session, species),
            "listed": service.listed(species),
            "shipped": service.shipped(species),
        },
    )


@router.get("/{species_id}/edit", response_class=HTMLResponse, name="catalogue_edit")
async def edit_species(request: Request, session: SessionDep, species_id: int) -> Response:
    """Show the species form filled in."""
    species = _species_or_404(session, species_id)
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/form.html",
        context={"form": _form_of(species, get_language()), "species": species, **_choices()},
    )


@router.post("/{species_id}/edit", name="catalogue_save")
async def save_species(request: Request, session: SessionDep, species_id: int) -> Response:
    """Save a change to a species.

    The code of a shipped species stays as shipped. The seed finds the species
    by it, and one renamed would be shipped again at the next start, next to
    itself and fighting it for its prefix.
    """
    species = _species_or_404(session, species_id)
    language = get_language()
    form = forms.parse_species_form(await request.form(), service.CARE_SECTIONS)
    if species.source is RecordSource.BUILTIN:
        form.code = species.code
        form.errors.pop("code", None)
    _taken(session, form, species)
    if not form.valid:
        return _templates(request).TemplateResponse(
            request=request,
            name="catalogue/form.html",
            context={"form": form, "species": species, **_choices()},
            status_code=HTTPStatus.BAD_REQUEST,
        )

    _write(species, form, language)
    session.commit()
    _LOGGER.info("Saved the species %s", species.code)
    target = request.url_for("catalogue_species", species_id=species.id).path
    return RedirectResponse(f"{target}?saved=1", status_code=HTTPStatus.SEE_OTHER)


@router.post("/{species_id}/delete", name="catalogue_delete")
async def delete_species(request: Request, session: SessionDep, species_id: int) -> Response:
    """Take away a species nothing points at."""
    species = _species_or_404(session, species_id)
    if not service.delete(session, species):
        session.rollback()
        raise HTTPException(status_code=HTTPStatus.CONFLICT)
    session.commit()
    _LOGGER.info("Removed the species %s", species_id)
    target = request.url_for("catalogue_list").path
    return RedirectResponse(f"{target}?removed=1", status_code=HTTPStatus.SEE_OTHER)


@router.get("/{species_id}/diet", response_class=HTMLResponse, name="catalogue_diet")
async def edit_diet(request: Request, session: SessionDep, species_id: int) -> Response:
    """Show what the species eats, one line per group of food, to be changed."""
    species = _species_or_404(session, species_id)
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/diet_form.html",
        context={
            "species": species,
            "form": diet.form_of(session, species, get_language()),
            **_choices(),
        },
    )


@router.post("/{species_id}/diet", name="catalogue_diet_save")
async def save_diet(request: Request, session: SessionDep, species_id: int) -> Response:
    """Save what the species eats.

    What the feed form offers the species' animals changes with it, at once.
    """
    species = _species_or_404(session, species_id)
    form = diet.parse_diet_form(await request.form())
    if not form.valid:
        return _templates(request).TemplateResponse(
            request=request,
            name="catalogue/diet_form.html",
            context={"species": species, "form": form, **_choices()},
            status_code=HTTPStatus.BAD_REQUEST,
        )

    changed = diet.save_diet(session, species, form, get_language())
    session.commit()
    _LOGGER.info("Saved the diet of %s, %s lines changed", species.code, changed)
    target = request.url_for("catalogue_species", species_id=species.id).path
    return RedirectResponse(f"{target}?saved=1#diet", status_code=HTTPStatus.SEE_OTHER)


@router.get("/{species_id}/supplements", response_class=HTMLResponse, name="catalogue_supplements")
async def edit_supplements(request: Request, session: SessionDep, species_id: int) -> Response:
    """Show what the species is given of each supplement, to be changed."""
    species = _species_or_404(session, species_id)
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/supplements_form.html",
        context={
            "species": species,
            "form": supplements.form_of(session, species, get_language()),
            "advices": supplements.ADVICES,
        },
    )


@router.post("/{species_id}/supplements", name="catalogue_supplements_save")
async def save_supplements(request: Request, session: SessionDep, species_id: int) -> Response:
    """Save what the species is given of each supplement."""
    species = _species_or_404(session, species_id)
    form = supplements.parse_form(await request.form())
    if not form.valid:
        return _templates(request).TemplateResponse(
            request=request,
            name="catalogue/supplements_form.html",
            context={"species": species, "form": form, "advices": supplements.ADVICES},
            status_code=HTTPStatus.BAD_REQUEST,
        )

    changed = supplements.save(session, species, form, get_language())
    session.commit()
    _LOGGER.info("Saved the supplements of %s, %s lines changed", species.code, changed)
    target = request.url_for("catalogue_species", species_id=species.id).path
    return RedirectResponse(f"{target}?saved=1#supplements", status_code=HTTPStatus.SEE_OTHER)


def _substrate_or_404(session: Session, substrate_id: int) -> Substrate:
    found = session.get(Substrate, substrate_id)
    if found is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    return found


def _substrate_taken(
    session: Session, form: substrates.SubstrateForm, substrate: Substrate | None
) -> None:
    found = session.scalar(select(Substrate).where(Substrate.code == form.code))
    if found is not None and (substrate is None or found.id != substrate.id):
        form.errors["code"] = gettext(forms.ERROR_CODE_TAKEN)


def _substrate_page(
    request: Request,
    form: substrates.SubstrateForm,
    substrate: Substrate | None,
    status: HTTPStatus = HTTPStatus.OK,
) -> Response:
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/substrate_form.html",
        context={"form": form, "substrate": substrate, **_choices()},
        status_code=status,
    )


def _to_substrate(request: Request, substrate: Substrate, flag: str) -> RedirectResponse:
    target = request.url_for("catalogue_substrate", substrate_id=substrate.id).path
    return RedirectResponse(f"{target}?{flag}=1", status_code=HTTPStatus.SEE_OTHER)


@router.get("/substrates/new", response_class=HTMLResponse, name="catalogue_substrate_new")
async def new_substrate(request: Request) -> Response:
    """Show the empty substrate form."""
    return _substrate_page(request, substrates.SubstrateForm(), None)


@router.post("/substrates/new", name="catalogue_substrate_create")
async def create_substrate(request: Request, session: SessionDep) -> Response:
    """Write down a substrate the add-on did not know."""
    form = substrates.parse_substrate_form(await request.form())
    _substrate_taken(session, form, None)
    if not form.valid:
        return _substrate_page(request, form, None, HTTPStatus.BAD_REQUEST)
    substrate = Substrate(code=form.code, name_i18n=form.name_i18n)
    substrates.write_substrate(substrate, form, get_language())
    session.add(substrate)
    session.commit()
    _LOGGER.info("Wrote down the substrate %s", substrate.code)
    return _to_substrate(request, substrate, "created")


@router.get("/substrates/{substrate_id}", response_class=HTMLResponse, name="catalogue_substrate")
async def substrate_card(request: Request, session: SessionDep, substrate_id: int) -> Response:
    """Show one substrate: which species rate it how, and the places it lies in."""
    substrate = _substrate_or_404(session, substrate_id)
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/substrate.html",
        context={
            "card": views.substrate_card(session, substrate),
            "ratings": views.RATINGS,
            "created": request.query_params.get("created") == "1",
            "saved": request.query_params.get("saved") == "1",
        },
    )


@router.get(
    "/substrates/{substrate_id}/edit",
    response_class=HTMLResponse,
    name="catalogue_substrate_edit",
)
async def edit_substrate(request: Request, session: SessionDep, substrate_id: int) -> Response:
    """Show the substrate form filled in."""
    substrate = _substrate_or_404(session, substrate_id)
    return _substrate_page(
        request, substrates.form_of_substrate(substrate, get_language()), substrate
    )


@router.post("/substrates/{substrate_id}/edit", name="catalogue_substrate_save")
async def save_substrate(request: Request, session: SessionDep, substrate_id: int) -> Response:
    """Save a change to a substrate. A shipped one keeps its code, as a species does."""
    substrate = _substrate_or_404(session, substrate_id)
    form = substrates.parse_substrate_form(await request.form())
    if substrate.source is RecordSource.BUILTIN:
        form.code = substrate.code
        form.errors.pop("code", None)
    _substrate_taken(session, form, substrate)
    if not form.valid:
        return _substrate_page(request, form, substrate, HTTPStatus.BAD_REQUEST)
    substrates.write_substrate(substrate, form, get_language())
    session.commit()
    _LOGGER.info("Saved the substrate %s", substrate.code)
    return _to_substrate(request, substrate, "saved")


@router.post("/substrates/{substrate_id}/delete", name="catalogue_substrate_delete")
async def delete_substrate(request: Request, session: SessionDep, substrate_id: int) -> Response:
    """Take away a substrate no place is using."""
    substrate = _substrate_or_404(session, substrate_id)
    if not substrates.delete(session, substrate):
        session.rollback()
        raise HTTPException(status_code=HTTPStatus.CONFLICT)
    session.commit()
    _LOGGER.info("Removed the substrate %s", substrate_id)
    target = request.url_for("catalogue_substrates").path
    return RedirectResponse(f"{target}?removed=1", status_code=HTTPStatus.SEE_OTHER)


@router.get("/{species_id}/substrates", response_class=HTMLResponse, name="catalogue_ratings")
async def edit_ratings(request: Request, session: SessionDep, species_id: int) -> Response:
    """Show what the species makes of each substrate, to be changed."""
    species = _species_or_404(session, species_id)
    return _templates(request).TemplateResponse(
        request=request,
        name="catalogue/ratings_form.html",
        context={
            "species": species,
            "form": substrates.ratings_form_of(session, species, get_language()),
            **_choices(),
        },
    )


@router.post("/{species_id}/substrates", name="catalogue_ratings_save")
async def save_ratings(request: Request, session: SessionDep, species_id: int) -> Response:
    """Save what the species makes of each substrate."""
    species = _species_or_404(session, species_id)
    form = substrates.parse_ratings_form(await request.form(), substrates.every(session))
    if not form.valid:
        return _templates(request).TemplateResponse(
            request=request,
            name="catalogue/ratings_form.html",
            context={"species": species, "form": form, **_choices()},
            status_code=HTTPStatus.BAD_REQUEST,
        )
    changed = substrates.save_ratings(session, species, form, get_language())
    session.commit()
    _LOGGER.info("Saved the substrate ratings of %s, %s lines changed", species.code, changed)
    target = request.url_for("catalogue_species", species_id=species.id).path
    return RedirectResponse(f"{target}?saved=1#substrates", status_code=HTTPStatus.SEE_OTHER)
