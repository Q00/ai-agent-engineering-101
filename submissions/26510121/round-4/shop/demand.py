"""Bayesian demand forecaster: market sales per category per 10-minute bucket, given the village context.

    rate(category | context) = base(category) x factor(part of day) x factor(weekday) x factor(weather)
                               x factor(payday) x factor(market day)

Each bucket is one observation: the village context at its start and the market's settlements per category
during it. The model is a Poisson log-linear model fitted by iterative proportional fitting, with Gamma priors
that shrink every rate toward the market average and every context factor toward 1 (K pseudo-buckets of evidence).
A context value seen in only a few buckets therefore moves the forecast only a little; one seen often moves it fully.

The forecast's uncertainty is the Gamma-Poisson (negative binomial) predictive spread. Every forecast is kept and
scored once its bucket is over (mean absolute error and how often the outcome fell inside the 80% interval), so the
dashboard shows whether the model is getting better or only more confident.

Why multiplicative factors rather than one cell per full context: 5 dimensions with 4-7 values each give hundreds of
cells, most never observed; factors share strength across them and stay learnable from a day of data.
"""
from collections import defaultdict
import math

BUCKET = 600
DIMENSIONS = ("part", "weekday", "weather", "payday", "market_day")
K = 6.0          # pseudo-buckets: prior strength toward the average rate and toward factor 1
K_CATEGORY = 30.0  # pseudo-buckets pulling a category's own factor toward the shared one (backtest 12/2: 6 overfit)
CATEGORY_DIMENSIONS = ("part", "weather")   # per-category; the rest stay shared (all five overfit a day of data)
ROUNDS = 4       # alternating base/factor updates; the fit settles within a few rounds on this data
Z80 = 1.2816


def category_of(row):
    """The first two levels of the catalog path ("식품>채소"), or the kind when there is no path."""
    path = row.get("category") if isinstance(row, dict) else None
    if isinstance(path, str) and path.strip():
        return ">".join(part.strip() for part in path.split(">")[:2])
    return (row or {}).get("kind") or "기타"


def context_key(context, dimension):
    value = (context or {}).get(dimension)
    return str(bool(value)) if dimension in ("payday", "market_day") else str(value or "?")


def fit(buckets):
    """buckets: [{"context": {...}, "sales": {category: count}}] -> model dict."""
    buckets = [b for b in buckets if isinstance(b, dict) and isinstance(b.get("sales"), dict)]
    categories = sorted({c for b in buckets for c in b["sales"]})
    n = len(buckets)
    if not n or not categories:
        return {"buckets": n, "base": {}, "factors": {d: {} for d in DIMENSIONS}, "shape": {}}
    total = sum(sum(b["sales"].values()) for b in buckets)
    mean_rate = total / n / len(categories)
    factors = {d: defaultdict(lambda: 1.0) for d in DIMENSIONS}
    base = {}
    for _ in range(ROUNDS):
        # base rates given the current factors
        exposure = [math.prod(factors[d][context_key(b["context"], d)] for d in DIMENSIONS) for b in buckets]
        for c in categories:
            seen = sum(b["sales"].get(c, 0) for b in buckets)
            base[c] = (seen + K * mean_rate) / (sum(exposure) + K)
        # each factor given the base rates and the other factors
        for d in DIMENSIONS:
            observed, expected = defaultdict(float), defaultdict(float)
            for b, e in zip(buckets, exposure):
                key = context_key(b["context"], d)
                rest = e / factors[d][key]
                observed[key] += sum(b["sales"].values())
                expected[key] += rest * sum(base.values())
            prior = sum(base.values())
            factors[d] = defaultdict(lambda: 1.0, {key: (observed[key] + K * prior) / (expected[key] + K * prior)
                                                   for key in observed})
            exposure = [math.prod(factors[x][context_key(b["context"], x)] for x in DIMENSIONS) for b in buckets]
    shape = {c: sum(b["sales"].get(c, 0) for b in buckets) + K * mean_rate for c in categories}
    # v2 (12/2): each category gets its own context factors, shrunk toward the shared ones with K pseudo-buckets of
    # the category's own expected sales. With shared factors only, every category had the same lift (1.105 for all),
    # so the forecast could not reorder anything.
    by_category = {}
    for c in categories:
        own = {}
        for d in CATEGORY_DIMENSIONS:
            observed, expected = defaultdict(float), defaultdict(float)
            for b in buckets:
                key = context_key(b["context"], d)
                rest = math.prod(factors[x][context_key(b["context"], x)] for x in DIMENSIONS if x != d)
                observed[key] += b["sales"].get(c, 0)
                expected[key] += base[c] * rest
            own[d] = {key: (observed[key] + K_CATEGORY * base[c] * factors[d][key]) / (expected[key] + K_CATEGORY * base[c])
                      for key in observed}
        by_category[c] = own
    return {"buckets": n, "base": base, "shape": shape,
            "factors": {d: dict(f) for d, f in factors.items()}, "category_factors": by_category}


def predict(model, context, categories=None, shared_only=False):
    """{category: {"rate": expected sales per bucket, "low": 80% low, "high": 80% high, "lift": vs base}}"""
    shared = {d: model["factors"].get(d, {}).get(context_key(context, d), 1.0) for d in DIMENSIONS}
    own_factors = {} if shared_only else model.get("category_factors") or {}
    out = {}
    for c, rate in model["base"].items():
        if categories is not None and c not in categories:
            continue
        mine = own_factors.get(c) or {}
        lift = math.prod(mine.get(d, {}).get(context_key(context, d), shared[d]) for d in DIMENSIONS)
        mean = rate * lift
        alpha = max(model["shape"].get(c, 1.0), 1e-6)
        spread = math.sqrt(mean + mean * mean / alpha)          # negative binomial predictive sd
        out[c] = {"rate": round(mean, 4), "low": round(max(0.0, mean - Z80 * spread), 3),
                  "high": round(mean + Z80 * spread, 3), "lift": round(lift, 3)}
    return out


def score(forecasts, actual):
    """Mean absolute error and 80% interval coverage of one bucket's forecasts against what happened."""
    if not forecasts:
        return None
    errors, inside = [], 0
    for c, f in forecasts.items():
        got = actual.get(c, 0)
        errors.append(abs(got - f["rate"]))
        inside += f["low"] <= got <= f["high"]
    return {"mae": sum(errors) / len(errors), "coverage": inside / len(errors), "n": len(errors)}
