"""What the collection costs and what it brings in, season by season.

A season is the breeding season the rest of the add-on already speaks in:
July to June, written 2026/27. It is the year a keeper actually accounts for,
because the eggs of one summer are sold the next spring.

Three things are counted, each from where it is already recorded:

* the keeper's own expenses, by category, as typed on this screen;
* feeders bought in batches, from the purchase movements of the feeder stock
  that carry a unit price, so a box of crickets is not typed twice;
* sales, from the price paid on the day a sale was closed.

An expense typed here for food and the same batch recorded with a price on
the feeder screen would be counted twice; the screen says so, and the keeper
chooses one place for it. Nothing is estimated: a batch without a price costs
nothing here, and an animal offered but not sold earned nothing yet.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import Any, Final

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.enums import ExpenseCategory, StockReason
from app.i18n import get_timezone
from app.models import Animal, Expense, FeederItem, Sale, StockMovement
from app.sales import MAX_AMOUNT, SaleError, local_today, parse_amount

SEASON_PATTERN: Final[re.Pattern[str]] = re.compile(r"^(?P<start>\d{4})/(?P<end>\d{2})$")
SEASON_STARTS_IN_MONTH: Final[int] = 7
EARLIEST_EXPENSE: Final[date] = date(2000, 1, 1)
# A season ends on the first of July of the next year, which Python can only
# write up to the year 9999.
LATEST_SEASON_START: Final[int] = 9998
MAX_NOTE: Final[int] = 500

REASON_DATE: Final[str] = "date"
REASON_CATEGORY: Final[str] = "category"
REASON_AMOUNT: Final[str] = "amount"
REASON_SEASON: Final[str] = "season"


class CostError(Exception):
    """An expense or a season that cannot be read, carrying the reason."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Season:
    """One breeding season: the first of July to the last of June."""

    start: date

    @property
    def label(self) -> str:
        """The season as the add-on writes it, 2026/27."""
        return f"{self.start.year}/{(self.start.year + 1) % 100:02d}"

    @property
    def end(self) -> date:
        """The first day after the season."""
        return date(self.start.year + 1, SEASON_STARTS_IN_MONTH, 1)

    def instants(self) -> tuple[datetime, datetime]:
        """Return the season as UTC instants, its days taken in local time."""
        zone = get_timezone()
        begin = datetime.combine(self.start, time(0), tzinfo=zone).astimezone(UTC)
        finish = datetime.combine(self.end, time(0), tzinfo=zone).astimezone(UTC)
        return begin, finish


def season_of(day: date) -> Season:
    """Return the season a day falls in."""
    year = day.year if day.month >= SEASON_STARTS_IN_MONTH else day.year - 1
    return Season(start=date(year, SEASON_STARTS_IN_MONTH, 1))


def parse_season(raw: str | None) -> Season:
    """Read a season written as 2026/27; nothing written is the current one."""
    text = (raw or "").strip()
    if not text:
        return season_of(local_today())
    match = SEASON_PATTERN.match(text)
    if match is None:
        raise CostError(REASON_SEASON)
    start = int(match.group("start"))
    if (start + 1) % 100 != int(match.group("end")):
        raise CostError(REASON_SEASON)
    if not EARLIEST_EXPENSE.year <= start <= LATEST_SEASON_START:
        raise CostError(REASON_SEASON)
    return Season(start=date(start, SEASON_STARTS_IN_MONTH, 1))


def _local_day(moment: datetime) -> date:
    return moment.astimezone(get_timezone()).date()


def seasons_on_record(session: Session) -> list[Season]:
    """Return every season anything was spent or sold in, newest first.

    The current season is always there, so the screen has somewhere to start
    before the first expense is written.
    """
    found = {season_of(local_today()).start}
    for day in session.scalars(select(Expense.date)):
        found.add(season_of(day).start)
    for moment in session.scalars(select(Sale.sold_at).where(Sale.sold_at.is_not(None))):
        found.add(season_of(_local_day(moment)).start)
    purchases = select(StockMovement.ts).where(
        StockMovement.reason == StockReason.PURCHASE, StockMovement.unit_price.is_not(None)
    )
    for moment in session.scalars(purchases):
        found.add(season_of(_local_day(moment)).start)
    return [Season(start=start) for start in sorted(found, reverse=True)]


def add_expense(session: Session, form: Any) -> Expense:  # noqa: ANN401
    """Write one expense down, refusing a figure that is not an expense."""
    text = str(form.get("date") or "").strip()
    try:
        day = date.fromisoformat(text) if text else local_today()
    except ValueError as error:
        raise CostError(REASON_DATE) from error
    if day < EARLIEST_EXPENSE or day > local_today():
        raise CostError(REASON_DATE)
    try:
        category = ExpenseCategory(str(form.get("category") or "").strip())
    except ValueError as error:
        raise CostError(REASON_CATEGORY) from error
    try:
        amount = parse_amount(form.get("amount"))
    except SaleError as error:
        raise CostError(REASON_AMOUNT) from error
    if amount is None or amount <= 0 or amount > MAX_AMOUNT:
        raise CostError(REASON_AMOUNT)
    expense = Expense(
        date=day,
        category=category,
        amount=amount,
        note=str(form.get("note") or "").strip()[:MAX_NOTE] or None,
    )
    session.add(expense)
    session.flush()
    return expense


def remove_expense(session: Session, expense: Expense) -> None:
    """Take an expense back out."""
    session.delete(expense)
    session.flush()


@dataclass(frozen=True)
class FeedPurchase:
    """One batch of feeders bought, as the stock recorded it."""

    moved: StockMovement
    item: FeederItem | None
    cost: Decimal


@dataclass(frozen=True)
class FeedSale:
    """Feeders sold out of a colony, as the stock recorded it."""

    moved: StockMovement
    item: FeederItem | None
    amount: Decimal


@dataclass(frozen=True)
class SaleLine:
    """One sale closed in the season."""

    sale: Sale
    animal: Animal | None


@dataclass
class Ledger:
    """A season's money: what went out, what came in, and the difference."""

    season: Season
    expenses: list[Expense] = field(default_factory=list)
    purchases: list[FeedPurchase] = field(default_factory=list)
    sales: list[SaleLine] = field(default_factory=list)
    feed_sales: list[FeedSale] = field(default_factory=list)

    @property
    def by_category(self) -> dict[ExpenseCategory, Decimal]:
        """The typed expenses added up by category, every category present."""
        totals = {category: Decimal("0.00") for category in ExpenseCategory}
        for expense in self.expenses:
            totals[expense.category] += expense.amount
        return totals

    @property
    def feed_bought(self) -> Decimal:
        """What the feeder batches bought in the season cost."""
        return sum((line.cost for line in self.purchases), Decimal("0.00"))

    @property
    def costs(self) -> Decimal:
        """Everything spent in the season."""
        typed = sum((expense.amount for expense in self.expenses), Decimal("0.00"))
        return typed + self.feed_bought

    @property
    def revenue(self) -> Decimal:
        """Everything the season's closed sales and feeder sales brought in."""
        animals = sum(
            (line.sale.price for line in self.sales if line.sale.price is not None),
            Decimal("0.00"),
        )
        return animals + self.feed_sold

    @property
    def feed_sold(self) -> Decimal:
        """What the feeders sold in the season brought in."""
        return sum((line.amount for line in self.feed_sales), Decimal("0.00"))

    @property
    def result(self) -> Decimal:
        """What is left: the revenue less the costs, negative for a loss."""
        return self.revenue - self.costs


def purchase_cost(moved: StockMovement) -> Decimal | None:
    """Return what a bought batch cost, or None when no price was written down.

    The total, where there is one, is what was paid; a price each times the
    count is the older way, kept for batches entered by the piece.
    """
    if moved.price_total is not None:
        return moved.price_total.quantize(Decimal("0.01"))
    if moved.unit_price is not None:
        return (moved.unit_price * abs(moved.delta)).quantize(Decimal("0.01"))
    return None


def ledger(session: Session, season: Season) -> Ledger:
    """Return a season's expenses, feeder purchases and sales."""
    begin, finish = season.instants()
    book = Ledger(season=season)
    book.expenses = list(
        session.scalars(
            select(Expense)
            .where(Expense.date >= season.start, Expense.date < season.end)
            .order_by(Expense.date.desc(), Expense.id.desc())
        )
    )
    moves = session.scalars(
        select(StockMovement)
        .where(
            StockMovement.reason == StockReason.PURCHASE,
            or_(StockMovement.unit_price.is_not(None), StockMovement.price_total.is_not(None)),
            StockMovement.ts >= begin,
            StockMovement.ts < finish,
        )
        .order_by(StockMovement.ts.desc(), StockMovement.id.desc())
    )
    for moved in moves:
        cost = purchase_cost(moved)
        if cost is None:
            continue
        book.purchases.append(
            FeedPurchase(
                moved=moved,
                item=session.get(FeederItem, moved.feeder_item_id),
                cost=cost,
            )
        )
    for moved in session.scalars(
        select(StockMovement)
        .where(
            StockMovement.reason == StockReason.SALE,
            StockMovement.price_total.is_not(None),
            StockMovement.ts >= begin,
            StockMovement.ts < finish,
        )
        .order_by(StockMovement.ts.desc(), StockMovement.id.desc())
    ):
        if moved.price_total is None:
            continue
        book.feed_sales.append(
            FeedSale(
                moved=moved,
                item=session.get(FeederItem, moved.feeder_item_id),
                amount=moved.price_total.quantize(Decimal("0.01")),
            )
        )
    closed = session.scalars(
        select(Sale)
        .where(Sale.sold_at.is_not(None), Sale.sold_at >= begin, Sale.sold_at < finish)
        .order_by(Sale.sold_at.desc(), Sale.id.desc())
    )
    book.sales = [
        SaleLine(sale=sale, animal=session.get(Animal, sale.animal_id)) for sale in closed
    ]
    return book


def previous(season: Season) -> Season | None:
    """Return the season before, or None before the first one kept."""
    if season.start.year <= EARLIEST_EXPENSE.year:
        return None
    return Season(start=date(season.start.year - 1, SEASON_STARTS_IN_MONTH, 1))


def following(season: Season) -> Season | None:
    """Return the season after, or None past the last one a date can name."""
    if season.start.year >= LATEST_SEASON_START:
        return None
    return Season(start=season.end)


__all__ = [
    "REASON_AMOUNT",
    "REASON_CATEGORY",
    "REASON_DATE",
    "REASON_SEASON",
    "CostError",
    "FeedPurchase",
    "FeedSale",
    "Ledger",
    "SaleLine",
    "Season",
    "add_expense",
    "following",
    "ledger",
    "parse_season",
    "previous",
    "purchase_cost",
    "remove_expense",
    "season_of",
    "seasons_on_record",
]
