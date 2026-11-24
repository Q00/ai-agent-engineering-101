"""Learn demand from public village conditions and our own observed selling windows."""

from dataclasses import asdict, dataclass, replace
from math import ceil, floor, sqrt

from .policy import choose_supply


@dataclass(frozen=True)
class Village:
    day: int
    weekday: str
    part: str
    weather: str
    market_day: bool
    payday: bool
    households: int
    in_town: int
    observed_at: int
    wanting_to_come: int | None = None

    def fresh(self, now):
        return 0 <= now - self.observed_at <= 300

    def conditions(self):
        wet = self.weather in {"비", "눈"}
        # Active population is a capacity-constrained observation, not a queue of orders.
        traffic = min(4, self.in_town * 20 // self.households)
        waiting = None if self.wanting_to_come is None else self.wanting_to_come * 5 // self.households
        return self.part, wet, self.market_day, self.payday, traffic, self.weekday in {"토요일", "일요일"}, waiting


def public_context(payload, observed_at):
    """Keep aggregate facts only. Public household names do not enter the model."""
    fields = ("day", "weekday", "part", "weather", "market_day", "payday", "households", "in_town")
    if not isinstance(payload, dict) or not all(field in payload for field in fields):
        return None
    town, count = payload["in_town"], payload["households"]
    if (type(observed_at) is not int or observed_at < 0 or type(count) is not int or count < 1
            or not isinstance(town, list) or len(town) > count or type(payload["day"]) is not int
            or payload["day"] < 0 or any(type(payload[key]) is not bool for key in ("market_day", "payday"))
            or any(not isinstance(payload[k], str) or not 1 <= len(payload[k]) <= 20 for k in ("weekday", "part", "weather"))):
        return None
    waiting = payload.get("wanting_to_come")
    if type(waiting) is not int or not 0 <= waiting <= count:
        waiting = None
    return Village(*(payload[k] for k in fields[:-1]), len(town), observed_at, waiting)


@dataclass(frozen=True)
class DemandWindow:
    start: int
    end: int
    village: Village
    qualified: int
    offered: int
    settled: int
    fully_observed: bool

    def valid(self):
        return (type(self.fully_observed) is bool and self.fully_observed
                and type(self.start) is int and type(self.end) is int and self.start >= 0
                and 60 <= self.end - self.start <= 3600 and self.village.fresh(self.start)
                and all(type(x) is int for x in (self.qualified, self.offered, self.settled))
                and 0 <= self.settled <= self.offered <= self.qualified <= 500)


def record_window(store, epoch, sku, window, recorded_at):
    """Only actual observed periods and mature offer outcomes contribute to a forecast."""
    if not isinstance(sku, str) or not 1 <= len(sku) <= 64 or not window.valid() or type(recorded_at) is not int or recorded_at < window.end:
        raise ValueError("incomplete or invalid demand window")
    ref = f"{window.start}:{window.end}"
    return store.observe(epoch, f"village-demand:{sku}", ref, window.end, recorded_at, asdict(window))


def _history(store, epoch, sku, now):
    rows = store.memory(epoch, f"village-demand:{sku}", now, 7 * 86_400, limit=20)
    kept = []
    cutoff = now
    for row in rows:
        body = dict(row["body"])
        body["village"] = Village(**body["village"])
        item = DemandWindow(**body)
        if item.valid() and item.end <= cutoff:
            kept.append(item)
            cutoff = item.start
    return kept


def _totals(windows):
    return (
        sum(row.end - row.start for row in windows), sum(row.qualified for row in windows),
        sum(row.offered for row in windows), sum(row.settled for row in windows),
    )


@dataclass(frozen=True)
class DemandForecast:
    weak: int
    base: int
    strong: int
    windows: int
    contextual_windows: int
    offered: int
    applied_context: str


def _matches(pooled, current):
    conditions = current.conditions()
    views = (
        ("all_conditions", tuple(range(len(conditions)))),
        ("market_payday_time", (0, 2, 3)),
        ("weather_time", (0, 1)),
        ("traffic_time", (0, 4, 6)),
        ("weekend_time", (0, 5)),
    )
    for label, columns in views:
        selected = [row for row in pooled
                    if all(row.village.conditions()[i] == conditions[i] for i in columns)]
        seconds, qualified, offered, settled = _totals(selected)
        if len(selected) >= 3 and seconds >= 900 and offered >= 8:
            yield label, selected, (seconds, qualified, offered, settled)


def forecast(store, epoch, sku, current, now, sell_until):
    """Estimate sell-through from exposures; sparse contexts use the pooled SKU rate."""
    horizon = min(7200, sell_until - now)
    if horizon <= 0:
        return None
    pooled = _history(store, epoch, sku, now)
    seconds, qualified, offered, settled = _totals(pooled)
    if len(pooled) < 4 or seconds < 1200 or offered < 8:
        return None
    arrival_rate = qualified / seconds
    settle_rate = (settled + 1) / (offered + 2)
    expected = arrival_rate * settle_rate * horizon
    used, context_count = "pooled_sku", 0
    if current is not None and current.fresh(now):
        for label, chosen, (n_seconds, n_qualified, n_offered, n_settled) in _matches(pooled, current):
            # Separate comparison windows keep the contextual evidence from being counted twice.
            other_seconds, other_qualified, other_offered, other_settled = (
                seconds - n_seconds, qualified - n_qualified, offered - n_offered, settled - n_settled,
            )
            if other_seconds <= 0 or other_offered < 4:
                continue
            arrival_prior = other_qualified / other_seconds
            settle_prior = (other_settled + 1) / (other_offered + 2)
            local_rate = (n_qualified + 900 * arrival_prior) / (n_seconds + 900)
            local_settle = (n_settled + 8 * settle_prior) / (n_offered + 8)
            near = min(horizon, 1800)
            expected = local_rate * local_settle * near + arrival_rate * settle_rate * (horizon - near)
            used, context_count = label, len(chosen)
            break
    spread = sqrt(expected + 1)
    return DemandForecast(max(0, floor(expected - spread)), floor(expected), ceil(expected + spread),
                          len(pooled), context_count, offered, used)


def choose_contextual_supply(store, market, now, quotes, current, **constraints):
    """Use calibrated scenarios when available. The quote payment gate stays authoritative."""
    alternatives = []
    forecasts = {}
    by_horizon = {}
    if not market.current(now):
        return None, forecasts
    for quote in quotes:
        key = quote.sku, min(quote.sell_until, market.closes_at)
        if key not in by_horizon:
            by_horizon[key] = forecast(store, market.epoch, key[0], current, now, key[1])
        result = by_horizon[key]
        if result is not None:
            forecasts[quote.quote_id] = result
            quote = replace(quote, weak_demand=result.weak, base_demand=result.base, strong_demand=result.strong)
        alternatives.append(quote)
    return choose_supply(market, now, alternatives, **constraints), forecasts
