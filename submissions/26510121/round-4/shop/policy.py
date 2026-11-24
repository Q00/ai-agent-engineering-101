"""Bounded candidate generation and a shared finite-horizon cash objective."""

from dataclasses import dataclass
from fractions import Fraction
import unicodedata


@dataclass(frozen=True)
class Item:
    sku: str
    aliases: tuple[str, ...]
    form: str


@dataclass(frozen=True)
class Lot:
    unit_id: str
    sku: str
    expires_at: int | None
    grade: str


@dataclass(frozen=True)
class Sale:
    sku: str
    unit_ids: tuple[str, ...]
    price: int
    lower_value: Fraction
    expected_value: Fraction
    sample: int

    @property
    def unit_price(self):
        return self.price // len(self.unit_ids)


@dataclass(frozen=True)
class Market:
    epoch: str
    observed_at: int
    valid_until: int
    closes_at: int
    fee_bps: int
    fixed_fee: int
    cash: int
    committed_cash: int
    cash_reserve: int

    def current(self, now):
        return (
            bool(self.epoch) and self.observed_at <= now < min(self.valid_until, self.closes_at)
            and 0 <= self.fee_bps <= 10_000
            and min(self.fixed_fee, self.cash, self.committed_cash, self.cash_reserve) >= 0
        )

    def net_sale(self, price):
        return price - price * self.fee_bps // 10_000 - self.fixed_fee


def normalize(text):
    return "".join(ch for ch in unicodedata.normalize("NFKC", text).casefold() if ch.isalnum())


def match_catalog(text, items, form=None, *, preferred=()):
    """Only propose catalog matches. Unclear cases go to a question or ReAct."""
    query = normalize(text)
    matches = []
    for item in items:
        if form and form != item.form:
            continue
        names = set(map(normalize, (item.sku, *item.aliases)))
        lengths = [len(name) for name in names if len(name) >= 2 and name in query]
        if lengths:
            matches.append((max(lengths), item.sku))
    favorites = set(preferred)
    return tuple(sku for _, sku in sorted(matches, key=lambda m: (-m[0], m[1] not in favorites, m[1]))[:2])


def confirmation_probability(wins, observations):
    """Beta(1, 1) posterior mean and a conservative small-sample estimate."""
    if not 0 <= wins <= observations:
        raise ValueError("invalid settlement counts")
    return Fraction(wins + 1, observations + 2), Fraction(wins, observations + 2)


def checkout_prices(reference, budget, qty, max_discount_pct):
    if not reference or reference <= 0 or budget <= 0 or not 1 <= qty <= 50:
        return ()
    floor = (reference * (100 - max_discount_pct) + 99) // 100
    unit_floor = (floor + qty - 1) // qty
    options = {reference // qty, max(unit_floor, reference * 95 // (100 * qty)),
               min(budget, reference) // qty}
    return tuple(sorted(price for price in options
                        if price >= max(1, unit_floor) and price * qty <= min(budget, reference)))


def choose_sale(*, market, now, need_by, qty, budget, candidates, lots, prices,
                counts, hold_values, reserved=(), max_discount_pct=15, preferred=()):
    """Compare bounded price/stock bundles against keeping the stock.

    Prices and budget are for the entire request. Every unit is a separate
    potential checkout. counts(sku, price) uses full-request offers at that
    same total price, including only mature outcomes.
    """
    if (
        not market.current(now) or not now <= need_by < market.closes_at
        or not 1 <= qty <= 50 or budget <= 0
        or not 0 <= max_discount_pct <= 100
    ):
        return None
    used = set(reserved)
    eligible = {}
    for lot in lots:
        if lot.unit_id in used or lot.grade not in {"A", "B", "C"}:
            continue
        if lot.expires_at is not None and lot.expires_at <= need_by:
            continue
        used.add(lot.unit_id)
        eligible.setdefault(lot.sku, []).append(lot)

    options = []
    for sku in dict.fromkeys(tuple(candidates)[:2]):
        reference = prices.get(sku)
        available = sorted(eligible.get(sku, ()), key=lambda lot: (
            max(0, hold_values.get(lot.unit_id, 0)),
            lot.expires_at is None, lot.expires_at or 0, lot.unit_id,
        ))[:qty]
        if not reference or reference <= 0 or len(available) < qty:
            continue
        alternative = sum(max(0, hold_values.get(lot.unit_id, 0)) for lot in available)
        for unit_price in checkout_prices(reference, budget, qty, max_discount_pct):
            price = unit_price * qty
            net_per_unit = market.net_sale(unit_price)
            incremental = qty * net_per_unit - alternative
            if incremental <= 0:
                continue
            wins, sample = counts(sku, price)
            mean, lower = confirmation_probability(wins, sample)
            options.append(Sale(sku, tuple(lot.unit_id for lot in available), price,
                                lower * incremental, mean * incremental, sample))
    favorites = set(preferred)
    return max(options, key=lambda option: (
        option.lower_value, option.expected_value, option.sku in favorites, option.price, option.sku,
    ), default=None)


@dataclass(frozen=True)
class Supply:
    quote_id: str
    sku: str
    qty: int
    landed_cost: int
    ancillary_cost: int
    valid_until: int
    sell_until: int
    price: int
    stock_ahead: int
    weak_demand: int
    base_demand: int
    strong_demand: int


def choose_supply(market, now, quotes, *, max_units=10, max_cash_loss=0):
    """Return a single existing quote or no action. No market call is made."""
    if not market.current(now) or max_units < 1 or max_cash_loss < 0:
        return None
    budget = market.cash - market.committed_cash - market.cash_reserve
    horizon = market.closes_at
    options = []
    for quote in quotes:
        if not (
            quote.quote_id and 1 <= quote.qty <= min(max_units, 20)
            and now < min(quote.valid_until, quote.sell_until, horizon)
            and quote.landed_cost > 0 and quote.price > 0
            and quote.ancillary_cost >= 0 and quote.stock_ahead >= 0
            and 0 <= quote.weak_demand <= quote.base_demand <= quote.strong_demand
        ):
            continue
        cost = quote.landed_cost + quote.ancillary_cost
        net = market.net_sale(quote.price)
        if cost > budget or net <= 0:
            continue
        cash = [min(quote.qty, max(0, demand - quote.stock_ahead)) * net - cost for demand in (
            quote.weak_demand, quote.base_demand, quote.strong_demand,
        )]
        expected = Fraction(cash[0] + 2 * cash[1] + cash[2], 4)
        if expected > 0 and cash[0] >= -max_cash_loss:
            options.append((expected, cash[0], -cost, quote.quote_id, quote))
    return max(options, key=lambda option: option[:4])[-1] if options else None
