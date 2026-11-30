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

from app import feeder_records as records
from app import shop
from app.db import get_db_session
from app.i18n import local_today
from app.models import FeederItem

router = APIRouter(prefix="/shop", tags=["shop"])

SessionDep = Annotated[Session, Depends(get_db_session)]

TABS: Final[tuple[str, ...]] = ("sell", "prices", "sold")
NOTICES: Final[tuple[str, ...]] = ("sold_ok", "prices_ok", "removed")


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
