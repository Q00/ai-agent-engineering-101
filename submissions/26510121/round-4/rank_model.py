"""Re-estimate the private board's ranking from public features, with the top of the board weighted in.

The first fit (cash 0.73, settlements 0.22, repeat 0.05) orders 91% of all shop pairs but not the top: a shop with
10M cash sat 4th behind one with 0.94M. Ranking among the top is what 1st place needs, so candidates are scored on
pair accuracy over all shops AND over the top 15, and a candidate only replaces the current one when it orders the top
clearly better without losing the whole board.

Features (percentiles across ranked shops): cash, cash change over the last 24 h, book (cash + stock), settlements
total and in 24 h, unique buyers in 24 h, repeat buyers, SKU breadth, stock units (lower is better: held capital).
"""
import itertools
import random

FEATURES = ("cash", "cash_24h", "book", "settles", "settles_24h", "buyers_24h", "repeat", "skus", "-stock_units")
TOP = 15


def percentiles(values):
    n = len(values)
    return [(sum(w < v for w in values) + 0.5 * (sum(w == v for w in values) - 1)) / (n - 1) if n > 1 else 1.0
            for v in values]


def columns(rows):
    out = {}
    for name in FEATURES:
        key, sign = (name[1:], -1) if name.startswith("-") else (name, 1)
        out[name] = percentiles([sign * (r.get(key) or 0) for r in rows])
    return out


def accuracy(rows, cols, weights, top=None):
    score = [sum(w * cols[k][i] for k, w in weights.items()) for i in range(len(rows))]
    pairs = [(i, j) for i, j in itertools.combinations(range(len(rows)), 2)
             if top is None or (rows[i]["rank"] <= top and rows[j]["rank"] <= top)]
    if not pairs:
        return 0.0
    right = sum((score[i] > score[j]) == (rows[i]["rank"] < rows[j]["rank"]) for i, j in pairs if score[i] != score[j])
    return right / len(pairs)


def fit(rows, current, trials=6000, seed=7):
    """rows: [{"rank", feature...}]. Returns the best weights found and both accuracies, next to the current ones."""
    rows = [r for r in rows if type(r.get("rank")) is int]
    if len(rows) < 10:
        return None
    cols = columns(rows)
    base = {"weights": current, "all": accuracy(rows, cols, current), "top": accuracy(rows, cols, current, TOP)}
    rng = random.Random(seed)
    best = dict(base)
    for _ in range(trials):
        keys = rng.sample(FEATURES, rng.choice((2, 3, 4)))
        raw = [rng.random() for _ in keys]
        weights = {k: round(v / sum(raw), 3) for k, v in zip(keys, raw)}
        top, whole = accuracy(rows, cols, weights, TOP), accuracy(rows, cols, weights)
        if (top, whole) > (best["top"], best["all"]) and whole >= base["all"] - 0.02:
            best = {"weights": weights, "all": whole, "top": top}
    adopt = best["top"] >= base["top"] + 0.10
    return {"current": base, "best": best, "adopt": adopt, "shops": len(rows)}
