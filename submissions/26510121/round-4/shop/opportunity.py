"""Rank sale and replenishment opportunities from bounded normalized evidence."""

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
from statistics import median_low


REQUEST_TTL = 1800  # Cover a normal 20-minute restock cycle and opening jitter.


@dataclass(frozen=True)
class InquirySignal:
    ref: str
    epoch: str
    sku: str
    units: int
    budget_per_unit: int
    need_by: int
    observed_at: int
    valid_until: int
    active: bool = True  # set only after checking the buyer's stated constraints


def record_unfilled_request(store, *, epoch, session, sku, units, total_budget, need_by, now, active=True):
    """Persist only confirmed conditions, keyed by the actual A2A conversation and SKU."""
    if (not epoch or not isinstance(session, str) or not 1 <= len(session) <= 240
            or not isinstance(sku, str) or not sku.isalnum() or len(sku) > 64 or type(active) is not bool
            or any(type(value) is not int for value in (units, total_budget, need_by, now))
            or not 1 <= units <= 20 or total_budget < units or now < 0 or active and need_by <= now):
        return False
    ref = sha256(f"{session}\0{sku}".encode("utf-8")).hexdigest()
    signal = InquirySignal(ref, epoch, sku, units, total_budget // units, need_by, now,
                           min(need_by, now + REQUEST_TTL), active)
    return store.observe(epoch, f"unfilled:{sku}", f"{ref}:{now}", now, now, asdict(signal))


def unfilled_requests(store, epoch, sku, now):
    """Return current intent once per conversation; a closed request suppresses old versions."""
    rows = store.memory(epoch, f"unfilled:{sku}", now, REQUEST_TTL, limit=20)
    signals = latest_by((InquirySignal(**row["body"]) for row in rows), lambda row: row.ref, epoch, now)
    return tuple(signal for signal in signals if signal.active and now < signal.valid_until)


@dataclass(frozen=True)
class PublicSale:
    ref: str
    epoch: str
    shop: str
    sku: str
    price: int
    observed_at: int


@dataclass(frozen=True)
class PeerStock:
    sku: str
    epoch: str
    units: int
    shops_seen: int
    shops_visible: int
    observed_at: int


@dataclass(frozen=True)
class Shelf:
    sku: str
    sellable_units: int
    target_price: int
    upper_unit_cost: int  # includes estimated incremental charges until the real quote
    observed_at: int


@dataclass(frozen=True)
class Opportunity:
    sku: str
    action: str
    units: int
    score: int  # screen for Control, not a promised cash gain
    source: str
    evidence: tuple[str, ...]


def latest_by(records, key, epoch, now):
    latest = {}
    for record in records:
        if record.epoch != epoch or not 0 <= record.observed_at <= now:
            continue
        identity = key(record)
        old = latest.get(identity)
        if old is None or record.observed_at > old.observed_at:
            latest[identity] = record
        elif old.observed_at == record.observed_at and old != record:
            raise ValueError(f"conflicting event for {identity}")
    return latest.values()


def shortlist(*, market, own_shop, now, first_supply_ready_at, shelves, inquiries, public_sales,
              peer_stock, demand_age=900, market_age=3600, stock_age=120, own_stock_age=30, limit=5):
    """Return separate serve/quote candidates. Market events are settled sales only."""
    if not market.current(now) or not own_shop or min(demand_age, market_age, stock_age, own_stock_age, limit) <= 0:
        return []
    own_demand = defaultdict(list)
    for signal in latest_by(inquiries, lambda x: x.ref, market.epoch, now):
        if (signal.active and signal.units > 0 and signal.budget_per_unit > 0
                and now - signal.observed_at <= demand_age and now < min(signal.need_by, signal.valid_until)):
            own_demand[signal.sku].append(signal)
    peers = defaultdict(list)
    for sale in latest_by(public_sales, lambda x: x.ref, market.epoch, now):
        if now - sale.observed_at <= market_age and sale.shop != own_shop and sale.price > 0:
            peers[sale.sku].append(sale)
    supply = {
        row.sku: row for row in latest_by(peer_stock, lambda x: x.sku, market.epoch, now)
        if (now - row.observed_at <= stock_age and 3 <= row.shops_seen <= row.shops_visible
            and row.shops_seen * 2 >= row.shops_visible and row.units >= 0)
    }
    results = []
    unique_shelves = {}
    for shelf in shelves:
        if unique_shelves.setdefault(shelf.sku, shelf) != shelf:
            raise ValueError(f"conflicting shelf for {shelf.sku}")
    for shelf in unique_shelves.values():
        if (not 0 <= now - shelf.observed_at <= own_stock_age
                or shelf.sellable_units < 0 or min(shelf.target_price, shelf.upper_unit_cost) <= 0):
            continue
        available = shelf.sellable_units
        quantity, value, restock_value, restock_qty = 0, 0, 0, 0
        served, unmet = [], []
        for signal in sorted(own_demand.get(shelf.sku, ()), key=lambda x: (x.need_by, x.ref)):
            net = market.net_sale(min(signal.budget_per_unit, shelf.target_price))
            if net <= 0:
                continue
            served_units = min(available, signal.units)
            if served_units:
                quantity += served_units
                value += served_units * net
                available -= served_units
                served.append(signal.ref)
            if (signal.units > served_units and net > shelf.upper_unit_cost and first_supply_ready_at is not None
                    and now <= first_supply_ready_at < min(signal.need_by, signal.valid_until, market.closes_at)):
                units = min(signal.units - served_units, 3 - restock_qty)
                if units > 0:
                    restock_qty += units
                    restock_value += units * (net - shelf.upper_unit_cost)
                    unmet.append(signal.ref)
        if quantity:
            results.append(Opportunity(shelf.sku, "serve_stock", quantity, value, "live_inquiries", tuple(served[:3])))
        if restock_qty:
            results.append(Opportunity(shelf.sku, "request_quote", restock_qty, restock_value,
                                       "unfilled_inquiries", tuple(unmet[:3])))
            continue
        sales, stock = peers.get(shelf.sku, ()), supply.get(shelf.sku)
        if (not shelf.sellable_units and first_supply_ready_at is not None
                and now <= first_supply_ready_at < market.closes_at
                and stock is not None and stock.units <= 1
                and len(sales) >= 3 and len({sale.shop for sale in sales}) >= 2):
            benchmark = min(shelf.target_price, median_low(sale.price for sale in sales))
            gain = market.net_sale(benchmark) - shelf.upper_unit_cost
            if gain > 0:
                newest = sorted(sales, key=lambda sale: (-sale.observed_at, sale.ref))[:3]
                results.append(Opportunity(shelf.sku, "pilot_quote", 1, gain, "peer_sales_and_low_stock",
                                           tuple(sale.ref for sale in newest)))
    # Confirmed customer need is stronger evidence than peer-only discovery.
    order = {"serve_stock": 0, "request_quote": 1, "pilot_quote": 2}
    return sorted(results, key=lambda x: (order[x.action], -x.score, x.sku))[:min(limit, 10)]


@dataclass(frozen=True)
class Purchase:
    ref: str
    epoch: str
    verified_buyer: str
    sku: str
    context: str
    observed_at: int


def buyer_preferences(purchases, *, epoch, verified_buyer, now, max_age=30 * 86_400, limit=3):
    """Return repeat patterns only for the verified payer, or no history."""
    if not verified_buyer or max_age < 1 or limit < 1:
        return ()
    relevant = Counter(
        (row.sku, row.context) for row in latest_by(purchases, lambda x: x.ref, epoch, now)
        if row.verified_buyer == verified_buyer and now - row.observed_at <= max_age
    )
    return tuple(sorted(relevant.items(), key=lambda x: (-x[1], x[0]))[:min(5, limit)])
