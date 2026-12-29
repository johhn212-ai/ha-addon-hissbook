"""Screens for the animals: list, detail, create, edit and delete."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException

from app import animals as service
from app import (
    certificate,
    diet,
    feed_history,
    feeding,
    glance,
    growth,
    health,
    media,
    pedigree,
    placement,
    quarantine,
    quick,
    record_sheet,
    sales,
    summaries,
    wishlist_flow,
)
from app.charts import MIX_PERIODS, feed_mix, weight_chart
from app.db import get_db_session
from app.digits import is_whole
from app.entities import resolve_for_enclosure
from app.enums import (
    AnimalStatus,
    EntityRole,
    EventType,
    HatchPrecision,
    Origin,
    SaleChannel,
    Sex,
    SpeciesGroup,
    Zygosity,
)
from app.events import Weighing, latest, timeline, weight_series
from app.forms import AnimalForm, GeneEntry, parse_animal_form, validate_genes
from app.genotype_issues import issues_for, load_issues
from app.i18n import gettext, local_today
from app.models import Animal, Enclosure, Event, Gene, GeneLine, Quarantine, Species
from app.morphs import complex_names, compose_morph_name, load_naming
from app.readings import Reading, readings_for
from app.species import sorted_by_name

router = APIRouter(prefix="/animals", tags=["animals"])

SessionDep = Annotated[Session, Depends(get_db_session)]

# How much of the history the card shows before sending the keeper to the
# timeline. A screenful on a phone, not a scroll.
RECENT_EVENTS: int = 8


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _plans(session: Session, animal_id: int) -> dict[str, Any]:
    meant, origin = wishlist_flow.for_animal(session, animal_id)
    return {"plans_meant": meant, "plan_origin": origin}


def _quarantines(session: Session, animal_id: int, request: Request) -> dict[str, Any]:
    stretches = quarantine.history(session, animal_id)
    current = next((item for item in stretches if item.row.ended_on is None), None)
    return {
        "quarantine_open": current,
        "quarantine_past": [item for item in stretches if item.row.ended_on is not None],
        "quarantine_failure": request.query_params.get("quarantine"),
        "quarantine_days": quarantine.DEFAULT_DAYS,
    }


def _mix(session: Session, animal_id: int, request: Request) -> dict[str, Any]:
    """Return the feed mix of an animal over the period and in the mode asked for."""
    period = request.query_params.get("mix", "90")
    if period not in MIX_PERIODS:
        period = "90"
    taken_only = request.query_params.get("taken") == "1"
    statement = select(Event).where(Event.animal_id == animal_id, Event.type == EventType.FEED)
    if period != "all":
        since = datetime.now(UTC) - timedelta(days=int(period))
        statement = statement.where(Event.ts >= since)
    feeds: list[tuple[str, bool]] = []
    for event in session.scalars(statement):
        payload = event.payload
        if payload.get("pending"):
            continue
        taken = bool(payload.get("accepted", True))
        if taken_only and not taken:
            continue
        key = str(payload.get("food_group") or payload.get("prey") or "")
        feeds.append((key, taken))
    return {
        "mix": feed_mix(feeds),
        "mix_period": period,
        "mix_taken": taken_only,
        "mix_periods": MIX_PERIODS,
    }


def _growth(
    session: Session, animal: Animal, species: Species | None, weighings: list[Weighing]
) -> growth.Assessment | None:
    """Put the animal's weighings against the usual growth of its species, if one is known."""
    if species is None:
        return None
    return growth.assess(
        species.code,
        animal.hatch_date,
        animal.hatch_precision,
        weighings,
        growth.total_lengths(feed_history.length_series(session, animal.id)),
    )


def _shed_humidity(session: Session, where: Enclosure | None) -> Reading | None:
    """Return what the humidity of the place reads, for a shed that stuck.

    A shed in pieces is most often a dry place, and the reading is the first
    thing worth seeing next to it. Nothing at all without a place or without a
    humidity entity reaching it.
    """
    if where is None:
        return None
    entities = resolve_for_enclosure(session, where)
    humidity = entities.get(EntityRole.HUMIDITY)
    if humidity is None:
        return None
    for reading in readings_for(session, where, {EntityRole.HUMIDITY: humidity}):
        return reading
    return None


# The parts of the card, in the order of its tabs.
CARD_TABS: Final[tuple[str, ...]] = (
    "overview",
    "log",
    "health",
    "care",
    "about",
    "photos",
    "sale",
)
# What the redirect after a form carries, and the part that form is in. The
# part is opened by the server, so the answer is seen without any script.
ANSWERED_IN: Final[tuple[tuple[str, frozenset[str]], ...]] = (
    (
        "log",
        frozenset({"logged", "failed", "reason", "check", "undone", "confirmed"}),
    ),
    ("health", frozenset({"health", "quarantine"})),
    ("sale", frozenset({"sale_error", "sale_done"})),
    ("photos", frozenset({"uploaded", "removed"})),
)


def _card_tab(request: Request) -> str:
    """Return which part of the card to open."""
    asked = request.query_params.get("tab")
    if asked in CARD_TABS:
        return asked
    given = set(request.query_params)
    for name, params in ANSWERED_IN:
        if given & params:
            return name
    return CARD_TABS[0]


def _species_in_order(session: Session) -> list[Species]:
    """Return the species as the reader's language sorts their names."""
    return sorted_by_name(list(session.scalars(select(Species))))


def _species_by_group(session: Session) -> list[tuple[SpeciesGroup, list[Species]]]:
    """Return the species by kind of animal, in the order the list shows the kinds."""
    found: dict[SpeciesGroup, list[Species]] = {}
    for species in _species_in_order(session):
        found.setdefault(species.group or SpeciesGroup.OTHER, []).append(species)
    return [(group, found[group]) for group in service.GROUP_ORDER if group in found]


def _most_kept(session: Session, species: list[Species]) -> Species:
    """Return the species a new animal most likely is: the one kept most.

    With twenty-one species shipped, the first in the alphabet is an axolotl,
    and a keeper of ball pythons would otherwise change the choice every time.
    """
    rows = session.execute(
        select(Animal.species_id, func.count())
        .where(Animal.deleted_at.is_(None))
        .group_by(Animal.species_id)
    ).all()
    counts: dict[int, int] = dict(rows)
    return max(species, key=lambda one: counts.get(one.id, 0))


def _reference_data(session: Session) -> dict[str, Any]:
    return {
        "species_list": _species_in_order(session),
        "enclosures": list(session.scalars(select(Enclosure).order_by(Enclosure.name))),
        "statuses": list(AnimalStatus),
        "sexes": list(Sex),
        "origins": list(Origin),
        "precisions": list(HatchPrecision),
        "zygosities": list(Zygosity),
        "complex_names": complex_names(session),
    }


def _genes_for(session: Session, species_id: int) -> list[Gene]:
    """Return the genes of a species by name; the picker hides the withdrawn ones it can."""
    return list(
        session.scalars(
            select(Gene).where(Gene.species_id == species_id).order_by(Gene.name, Gene.id)
        )
    )


def _lines_for(session: Session, genes: list[Gene]) -> list[GeneLine]:
    """Return the lines of the given genes, grouped by gene."""
    if not genes:
        return []
    statement = (
        select(GeneLine)
        .where(GeneLine.gene_id.in_([gene.id for gene in genes]))
        .order_by(GeneLine.gene_id, GeneLine.id)
    )
    return list(session.scalars(statement))


def _parents_for(session: Session, species_id: int) -> dict[str, list[Animal]]:
    statement = (
        select(Animal)
        .where(Animal.species_id == species_id, Animal.deleted_at.is_(None))
        .order_by(Animal.uid)
    )
    animals = list(session.scalars(statement))
    return {
        "sires": [animal for animal in animals if animal.sex is Sex.MALE],
        "dams": [animal for animal in animals if animal.sex is Sex.FEMALE],
    }


def _filters_from(request: Request) -> service.AnimalFilters:
    query = request.query_params

    def enum_value[T](key: str, enum: type[T]) -> T | None:
        raw = query.get(key)
        if not raw:
            return None
        try:
            return enum(raw)  # type: ignore[call-arg]
        except ValueError:
            return None

    def integer(key: str) -> int | None:
        raw = query.get(key)
        if not raw:
            return None
        try:
            return int(raw)
        except ValueError:
            return None

    return service.AnimalFilters(
        species_id=integer("species_id"),
        status=enum_value("status", AnimalStatus),
        sex=enum_value("sex", Sex),
        enclosure_id=integer("enclosure_id"),
        search=query.get("search") or None,
        group=enum_value("group", SpeciesGroup),
    )


def _form_from_animal(session: Session, animal: Animal) -> AnimalForm:
    carried = service.carried_genes(session, [animal.id])[animal.id]
    return AnimalForm(
        species_id=animal.species_id,
        name=animal.name,
        sex=animal.sex,
        hatch_date=animal.hatch_date,
        hatch_precision=animal.hatch_precision,
        acquired_date=animal.acquired_date,
        origin=animal.origin,
        breeder=animal.breeder,
        purchase_price=animal.purchase_price,
        status=animal.status,
        enclosure_id=animal.enclosure_id,
        sire_id=animal.sire_id,
        dam_id=animal.dam_id,
        notes=animal.notes,
        version=animal.version,
        genes=[
            GeneEntry(
                gene_id=entry.gene.id,
                zygosity=entry.zygosity,
                probability=entry.probability,
                line_id=entry.line.id if entry.line is not None else None,
                line_verified=entry.line_verified,
            )
            for entry in carried
        ],
    )


@router.get("", response_class=HTMLResponse, name="animals_list")
async def list_animals(request: Request, session: SessionDep) -> Response:
    """Show the animals, narrowed by the filters in the query string."""
    filters = _filters_from(request)
    rows = service.list_animals(session, filters)
    context = {
        "rows": rows,
        "sections": service.sections(rows),
        "groups_kept": service.groups_kept(session),
        "species_by_group": _species_by_group(session),
        "filters": filters,
        "total": service.count_animals(session),
        "covers": media.cover_ids(session, [row.animal.id for row in rows]),
        **_reference_data(session),
    }
    return _templates(request).TemplateResponse(
        request=request, name="animals/list.html", context=context
    )


@router.get("/new", response_class=HTMLResponse, name="animals_new")
async def new_animal(request: Request, session: SessionDep) -> Response:
    """Show an empty form for a new animal."""
    species = _species_in_order(session)
    if not species:
        raise HTTPException(status_code=HTTPStatus.SERVICE_UNAVAILABLE)
    requested = request.query_params.get("species_id")
    known = {one.id for one in species}
    if requested and is_whole(requested) and int(requested) in known:
        species_id = int(requested)
    else:
        species_id = _most_kept(session, species).id
    form = AnimalForm(species_id=species_id)
    context = {
        "form": form,
        "animal": None,
        "genes": (genes := _genes_for(session, species_id)),
        "lines": _lines_for(session, genes),
        **_parents_for(session, species_id),
        **_reference_data(session),
    }
    return _templates(request).TemplateResponse(
        request=request, name="animals/form.html", context=context
    )


@router.post("", name="animals_create")
async def create_animal(request: Request, session: SessionDep) -> Response:
    """Create an animal from the submitted form."""
    data = await request.form()
    form = parse_animal_form(data, local_today())
    genes = {gene.id: gene for gene in _genes_for(session, form.species_id)}
    lines = _lines_for(session, list(genes.values()))
    validate_genes(form, genes, {line.id: line for line in lines})

    if not form.valid:
        context = {
            "form": form,
            "animal": None,
            "genes": list(genes.values()),
            "lines": lines,
            **_parents_for(session, form.species_id),
            **_reference_data(session),
        }
        return _templates(request).TemplateResponse(
            request=request,
            name="animals/form.html",
            context=context,
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        )

    animal = service.create_animal(session, form)
    session.commit()
    return RedirectResponse(
        request.url_for("animals_detail", animal_id=animal.id).path,
        status_code=HTTPStatus.SEE_OTHER,
    )


@router.get("/{animal_id}", response_class=HTMLResponse, name="animals_detail")
async def animal_detail(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Show one animal with its genetics and its parents."""
    animal = service.get_animal(session, animal_id)
    if animal is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    carried = service.carried_genes(session, [animal.id])[animal.id]
    naming = load_naming(session)
    # Asked once per screen. Reading the gallery without it would stat every
    # file against a share that may be asleep.
    share = media.share_ready()
    where = session.get(Enclosure, animal.enclosure_id) if animal.enclosure_id else None
    species = session.get(Species, animal.species_id)
    recent = list(session.scalars(timeline(animal.id).limit(RECENT_EVENTS)))
    log = quick.context(session, animal, species, where)
    answer = quick.outcome(request, session, {animal.id}, animal.enclosure_id)
    morph = compose_morph_name(carried, naming)
    sale = sales.sale_of(session, animal)
    seen = glance.of(session, animal, species)
    meal = feeding.last_meal(session, animal.id)
    meal_day = feed_history.last_feed_day(session, animal.id)
    weighings = weight_series(session, animal.id)
    named = [
        *recent,
        *([meal] if meal is not None else []),
        *quick.named_feeds(session, log, answer["logged"]),
        *(meal_day.entries if meal_day is not None else []),
    ]
    context = {
        "animal": animal,
        "species": species,
        "card_tab": _card_tab(request),
        **log,
        **answer,
        "last_meal": meal,
        "meal_day": meal_day,
        "last_length": latest(session, animal.id, EventType.LENGTH),
        "feeders_named": diet.feeders_named(session, named),
        "returnable": feeding.returnable(session, recent),
        "put_back": feeding.put_back_ids(session, recent),
        "enclosure": session.get(Enclosure, animal.enclosure_id) if animal.enclosure_id else None,
        "carried": carried,
        "morph": morph,
        "issues": issues_for(carried, load_issues(session), animal.sex),
        "complex_names": complex_names(session),
        "sire": session.get(Animal, animal.sire_id) if animal.sire_id else None,
        "dam": session.get(Animal, animal.dam_id) if animal.dam_id else None,
        "pedigree": pedigree.of(session, animal),
        "sale": sale,
        "advert": (
            sales.advert(session, animal, species, morph, sale)
            if sale is not None and species is not None
            else ""
        ),
        "channels": list(SaleChannel),
        "today": sales.local_today(),
        "sale_error": request.query_params.get("sale_error"),
        "sale_done": request.query_params.get("sale_done"),
        "certify": certificate.fonts_available(),
        "chart": weight_chart(weighings),
        "growth": _growth(session, animal, species, weighings),
        **_mix(session, animal.id, request),
        "glance": seen,
        "shed_humidity": _shed_humidity(session, where) if seen.shed_incomplete else None,
        "cover": media.cover_ids(session, [animal.id]).get(animal.id) if share else None,
        "recent": recent,
        "fit": placement.judge(session, animal, where) if where is not None else None,
        "care": (
            summaries.animal_summary(session, animal, species) if species is not None else None
        ),
        "share_ready": share,
        "photos": media.photos_for(session, animal.id) if share else [],
        "papers": media.papers_for(session, animal.id) if share else [],
        **_quarantines(session, animal.id, request),
        "health_cases": health.cases_for(session, animal.id),
        "health_failure": request.query_params.get("health"),
        "health_kinds": health.WRITTEN_KINDS,
        **_plans(session, animal.id),
    }
    return _templates(request).TemplateResponse(
        request=request, name="animals/detail.html", context=context
    )


HISTORY_TABS: tuple[str, ...] = ("feed", "weight", "length", "shed")


@router.get("/{animal_id}/history", response_class=HTMLResponse, name="animals_history")
async def animal_history(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Show what an animal ate day by day, and its weight, length and sheds over time."""
    animal = service.get_animal(session, animal_id)
    if animal is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    species = session.get(Species, animal.species_id)
    tab = request.query_params.get("tab", "feed")
    if tab not in HISTORY_TABS or (tab == "shed" and species is not None and not species.sheds):
        tab = "feed"
    period = request.query_params.get("period", feed_history.DEFAULT_PERIOD)
    if period not in feed_history.HISTORY_PERIODS:
        period = feed_history.DEFAULT_PERIOD
    days = feed_history.feed_days(session, animal.id, feed_history.since_for(period))
    totals = feed_history.summary(days)
    weighings = weight_series(session, animal.id)
    lengths = feed_history.length_series(session, animal.id)
    every_feed = [entry for day in days for entry in day.entries]
    context = {
        "animal": animal,
        "species": species,
        "history_tab": tab,
        "period": period,
        "periods": feed_history.HISTORY_PERIODS,
        "days": days,
        "totals": totals,
        "feeders_named": diet.feeders_named(session, every_feed),
        "put_back": feeding.put_back_ids(session, every_feed),
        "chart": weight_chart(weighings),
        "growth": growth.assess(
            species.code if species is not None else None,
            animal.hatch_date,
            animal.hatch_precision,
            weighings,
            growth.total_lengths(lengths),
        ),
        "weights": feed_history.steps(weighings),
        "lengths": [
            (
                measure,
                weight_chart(feed_history.as_points(series)),
                feed_history.steps(feed_history.as_points(series)),
            )
            for measure, series in lengths.items()
        ],
        "length_count": sum(len(series) for series in lengths.values()),
        "sheds": feed_history.sheds(session, animal.id) if species is None or species.sheds else [],
        "feed_today": local_today(),
    }
    return _templates(request).TemplateResponse(
        request=request, name="animals/history.html", context=context
    )


@router.get("/{animal_id}/edit", response_class=HTMLResponse, name="animals_edit")
async def edit_animal(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Show the form filled with an existing animal."""
    animal = service.get_animal(session, animal_id)
    if animal is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    form = _form_from_animal(session, animal)
    context = {
        "form": form,
        "animal": animal,
        "genes": (genes := _genes_for(session, animal.species_id)),
        "lines": _lines_for(session, genes),
        **_parents_for(session, animal.species_id),
        **_reference_data(session),
    }
    return _templates(request).TemplateResponse(
        request=request, name="animals/form.html", context=context
    )


@router.post("/{animal_id}", name="animals_update")
async def update_animal(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Save the form over an existing animal, refusing a stale version."""
    animal = service.get_animal(session, animal_id)
    if animal is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)

    data = await request.form()
    form = parse_animal_form(data, local_today())
    genes = {gene.id: gene for gene in _genes_for(session, form.species_id)}
    lines = _lines_for(session, list(genes.values()))
    validate_genes(form, genes, {line.id: line for line in lines})

    if form.version is not None and form.version != animal.version:
        raise HTTPException(status_code=HTTPStatus.CONFLICT)

    if not form.valid:
        context = {
            "form": form,
            "animal": animal,
            "genes": list(genes.values()),
            "lines": lines,
            **_parents_for(session, form.species_id),
            **_reference_data(session),
        }
        return _templates(request).TemplateResponse(
            request=request,
            name="animals/form.html",
            context=context,
            status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        )

    service.update_animal(session, animal, form)
    session.commit()
    return RedirectResponse(
        request.url_for("animals_detail", animal_id=animal.id).path,
        status_code=HTTPStatus.SEE_OTHER,
    )


@router.post("/{animal_id}/delete", name="animals_delete")
async def delete_animal(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Mark an animal as deleted and return to the list."""
    animal = service.get_animal(session, animal_id)
    if animal is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    service.soft_delete_animal(session, animal)
    session.commit()
    return RedirectResponse(request.url_for("animals_list").path, status_code=HTTPStatus.SEE_OTHER)


def _to_quarantine(request: Request, animal_id: int, reason: str | None = None) -> Response:
    target = request.url_for("animals_detail", animal_id=animal_id).path
    query = f"?quarantine={reason}" if reason else "?tab=health"
    return RedirectResponse(f"{target}{query}#quarantine", status_code=HTTPStatus.SEE_OTHER)


@router.post("/{animal_id}/quarantine", name="quarantine_start")
async def start_quarantine(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Open a quarantine for an animal."""
    animal = service.get_animal(session, animal_id)
    if animal is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    form = await request.form()
    try:
        quarantine.start(
            session,
            animal,
            started_on=str(form.get("started_on") or "") or None,
            planned_days=str(form.get("planned_days") or "") or None,
            reason=str(form.get("reason") or "") or None,
            today=local_today(),
        )
    except quarantine.QuarantineError as error:
        session.rollback()
        return _to_quarantine(request, animal_id, error.reason)
    session.commit()
    return _to_quarantine(request, animal_id)


@router.post("/{animal_id}/quarantine/{quarantine_id}/end", name="quarantine_end")
async def end_quarantine(
    request: Request, session: SessionDep, animal_id: int, quarantine_id: int
) -> Response:
    """Close an animal's quarantine."""
    row = session.get(Quarantine, quarantine_id)
    if row is None or row.animal_id != animal_id or row.ended_on is not None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    form = await request.form()
    try:
        quarantine.end(
            session, row, ended_on=str(form.get("ended_on") or "") or None, today=local_today()
        )
    except quarantine.QuarantineError as error:
        session.rollback()
        return _to_quarantine(request, animal_id, error.reason)
    session.commit()
    return _to_quarantine(request, animal_id)


@router.get("/{animal_id}/record.pdf", name="animals_record_pdf")
async def record_pdf(request: Request, session: SessionDep, animal_id: int) -> Response:
    """Print the animal's whole record: weights, sheds, health, feeds."""
    animal = service.get_animal(session, animal_id)
    if animal is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    species = session.get(Species, animal.species_id)
    if species is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    carried = service.carried_genes(session, [animal.id])[animal.id]
    morph = compose_morph_name(carried, load_naming(session))
    try:
        document = record_sheet.render(
            session, record_sheet.data_for(session, animal, species, morph, local_today())
        )
    except certificate.CertificateError:
        return _templates(request).TemplateResponse(
            request=request,
            name="error.html",
            context={
                "status": HTTPStatus.SERVICE_UNAVAILABLE.value,
                "message": gettext(
                    "The record cannot be printed: its typeface is missing from the add-on."
                ),
            },
            status_code=HTTPStatus.SERVICE_UNAVAILABLE,
        )
    name = f"{animal.uid}-record.pdf"
    return Response(
        content=document,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{name}"'},
    )
