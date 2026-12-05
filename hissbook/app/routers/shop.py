"""The shop: sell feeders from one form, keep a price list, see what was sold.

Three tabs on one page. *Sell* lists every size of every species a colony
keeps with what is in stock and its price; a keeper types how many of each
went and to whom, and the order is written in one go. *Price list* is a price
a piece by size. *Sold* is the orders, newest first, each taken back as one,
and the animals on offer or sold from their own cards.
"""

from __future__ import annotations

from decimal import Decimal
from http import HTTPStatus
from typing import Annotated, Any, Final

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session
from starlette.datastructures import FormData
from starlette.exceptions import HTTPException

from app import animals as animal_service
from app import feeder_records as records
from app import sales, shop
from app.db import get_db_session
from app.enums import SaleChannel
from app.i18n import local_today
from app.models import FeederItem

router = APIRouter(prefix="/shop", tags=["shop"])

SessionDep = Annotated[Session, Depends(get_db_session)]

TABS: Final[tuple[str, ...]] = ("sell", "animals", "prices", "sold")
NOTICES: Final[tuple[str, ...]] = ("sold_ok", "prices_ok", "removed", "offered", "animal_done")
STEPS: Final[frozenset[str]] = frozenset({"offer", "withdraw", "reserve", "release", "sell"})


def _templates(request: Request) -> Any:  # noqa: ANN401
    return request.app.state.templates


def _user(request: Request) -> str | None:
    state: dict[str, Any] = request.scope.get("state", {})
    user = state.get("user")
    return user if isinstance(user, str) and user else None


def _page(
    request: Request,
    session: Session,
    *,
    tab: str = "sell",
    errors: dict[str, str] | None = None,
    form: FormData | None = None,
    status: int = HTTPStatus.OK,
) -> Response:
    today = local_today()
    blocks = shop.offer(session, today)
    orders = shop.history(session)
    context = {
        "shop_tab": tab if tab in TABS else "sell",
        "blocks": blocks,
        "orders": orders,
        "sold_total": sum(
            (order.total for order in orders if order.total is not None), start=Decimal(0)
        ),
        "on_offer": shop.animals_on_offer(session),
        "for_sale": shop.for_sale(session),
        "offerable": shop.offerable(session),
        "channels": list(SaleChannel),
        "sale_error": request.query_params.get("sale_error"),
        "sale_animal": request.query_params.get("animal"),
        "animals_sold": shop.animals_sold(session),
        "today": today,
        "errors": errors or {},
        "form": form,
        "notice": next((key for key in NOTICES if request.query_params.get(key)), None),
        "species_wanted": request.query_params.get("species"),
    }
    return _templates(request).TemplateResponse(
        request=request, name="shop/page.html", context=context, status_code=status
    )


def _to(request: Request, tab: str, notice: str) -> Response:
    target = request.url_for("shop_page").path
    return RedirectResponse(f"{target}?tab={tab}&{notice}=1", status_code=HTTPStatus.SEE_OTHER)


def _items(session: Session) -> list[FeederItem]:
    return [row.item for block in shop.offer(session) for row in block.rows]


@router.get("", response_class=HTMLResponse, name="shop_page")
async def page(request: Request, session: SessionDep) -> Response:
    """Show the shop on the tab asked for."""
    return _page(request, session, tab=request.query_params.get("tab") or "sell")


@router.post("/sell", name="shop_sell")
async def sell(request: Request, session: SessionDep) -> Response:
    """Write one order: how many of each size went, to whom and for how much."""
    form = await request.form()
    today = local_today()
    wanted: list[shop.Wanted] = []
    try:
        day = records.day_of(form.get("day"), today)
        for item in _items(session):
            count = shop.count_of(form.get(f"count_{item.id}"))
            if count:
                wanted.append(
                    shop.Wanted(
                        item=item,
                        count=count,
                        unit_price=shop.price_of(form.get(f"price_{item.id}")),
                    )
                )
        shop.sell(
            session,
            wanted,
            day=day,
            buyer=str(form.get("buyer") or "").strip() or None,
            note=str(form.get("note") or "").strip() or None,
            user=_user(request),
        )
    except shop.ShopError as error:
        session.rollback()
        return _page(
            request,
            session,
            errors={error.field: error.message},
            form=form,
            status=HTTPStatus.UNPROCESSABLE_ENTITY,
        )
    except records.RecordError as error:
        session.rollback()
        return _page(
            request,
            session,
            errors={"day": error.message},
            form=form,
            status=HTTPStatus.UNPROCESSABLE_ENTITY,
        )
    session.commit()
    return _to(request, "sold", "sold_ok")


@router.post("/prices", name="shop_prices")
async def save_prices(request: Request, session: SessionDep) -> Response:
    """Save the price list: a price a piece for each size, empty for none."""
    form = await request.form()
    try:
        for item in _items(session):
            key = f"price_{item.id}"
            if key in form:
                shop.set_price(session, item, shop.price_of(form.get(key)))
    except shop.ShopError as error:
        session.rollback()
        return _page(
            request,
            session,
            tab="prices",
            errors={error.field: error.message},
            form=form,
            status=HTTPStatus.UNPROCESSABLE_ENTITY,
        )
    session.commit()
    return _to(request, "prices", "prices_ok")


@router.post("/orders/{ref}/delete", name="shop_order_delete")
async def remove_order(request: Request, session: SessionDep, ref: str) -> Response:
    """Take a sale back; what it took out of the stock counts again."""
    shop.remove(session, ref[:40])
    session.commit()
    return _to(request, "sold", "removed")


@router.post("/animals/offer", name="shop_animals_offer")
async def offer_animals(request: Request, session: SessionDep) -> Response:
    """Put the animals ticked up for sale at once, each at its own asking price."""
    form = await request.form()
    ticked = [raw for raw in form.getlist("animal_id") if str(raw).isdigit()]
    for raw in ticked:
        animal = animal_service.get_animal(session, int(raw))
        if animal is None:
            continue
        offer = {
            "asking_price": form.get(f"asking_{raw}"),
            "channel": form.get("channel"),
            "channel_note": form.get("channel_note"),
        }
        try:
            sales.offer(session, animal, offer)
        except sales.SaleError as error:
            session.rollback()
            target = request.url_for("shop_page").path
            return RedirectResponse(
                f"{target}?tab=animals&sale_error={error.reason}&animal={animal.id}#offer",
                status_code=HTTPStatus.SEE_OTHER,
            )
    session.commit()
    return _to(request, "animals", "offered")


@router.post("/animals/{animal_id}/{step}", name="shop_animal_step")
async def animal_step(request: Request, session: SessionDep, animal_id: int, step: str) -> Response:
    """Take one step of an animal's sale from the shop: the same steps as on its card."""
    if step not in STEPS:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    animal = animal_service.get_animal(session, animal_id)
    if animal is None:
        raise HTTPException(status_code=HTTPStatus.NOT_FOUND)
    form = await request.form()
    try:
        if step == "offer":
            sales.offer(session, animal, form)
        elif step == "withdraw":
            sales.withdraw(session, animal)
        elif step == "reserve":
            sales.reserve(session, animal, form)
        elif step == "release":
            sales.release(session, animal)
        else:
            sales.sell(session, animal, form)
    except sales.SaleError as error:
        session.rollback()
        target = request.url_for("shop_page").path
        return RedirectResponse(
            f"{target}?tab=animals&sale_error={error.reason}&animal={animal.id}#a{animal.id}",
            status_code=HTTPStatus.SEE_OTHER,
        )
    session.commit()
    return _to(request, "sold" if step == "sell" else "animals", "animal_done")


@router.get("/pricelist", response_class=HTMLResponse, name="shop_pricelist")
async def pricelist(request: Request, session: SessionDep) -> Response:
    """The price list on one page to print: logo, name, contacts and the priced sizes."""
    blocks = [
        block for block in shop.offer(session) if any(row.price is not None for row in block.rows)
    ]
    return _templates(request).TemplateResponse(
        request=request,
        name="shop/pricelist.html",
        context={"blocks": blocks, "today": local_today()},
    )
