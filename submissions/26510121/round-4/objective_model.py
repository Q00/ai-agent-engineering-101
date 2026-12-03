"""Objective estimator v2: learn the private board's ranking from how public features and ranks moved together.

v1 (rank_model.py) re-weighted nine fixed features on one board snapshot by random search: no new features, no
combinations, no other model, no test on data it had not seen, and its best candidate was never adopted.

v2 builds a panel of hourly snapshots (board ranks from .runtime/rank-snapshots.jsonl; cash, book and stock from the
board3 snapshots; settlements and buyers from the ledger events), then
  * engineers features: cash, cash change over 24 h, book, stock units/cost, settlements total and in 24 h, unique
    buyers in 24 h, turnover (24 h settlements per unit held), and two products (cash x settlements, cash x turnover);
  * fits two model families on the earlier 70% of hours: the v1 linear percentile score (random search over feature
    subsets) and a pairwise logistic model (every ordered pair of shops in a snapshot, top-15 pairs weighted 3x);
  * scores every candidate, and the weights in force, on the later 30% of hours it never saw: pairwise accuracy over
    all shops and over the top 15;
  * adopts a candidate only when it beats the weights in force on held-out top-15 accuracy by ADOPT_MARGIN without
    losing more than 0.02 on the whole board.
The adopted weights (feature -> weight, negative allowed) are what dashboard_watch's experiments() judges every
strategy change on, and what tune_knobs() aims the knobs at.
"""
import bisect
import collections
import itertools
import json
import math
import random

BASE = ("cash", "cash_24h", "book", "stock_units", "stock_cost", "settles", "settles_24h", "buyers_24h", "turnover")
PRODUCTS = (("cash", "settles_24h"), ("cash", "turnover"))
FEATURES = BASE + tuple(f"{a}*{b}" for a, b in PRODUCTS)
TOP = 15
ADOPT_MARGIN = 0.02
DAY = 86400


def percentiles(values):
    n = len(values)
    order = sorted(values)
    out = []
    for v in values:
        lo, hi = bisect.bisect_left(order, v), bisect.bisect_right(order, v)
        out.append((lo + (hi - lo - 1) / 2) / (n - 1) if n > 1 else 1.0)
    return out


def columns(rows):
    cols = {name: percentiles([r.get(name) or 0 for r in rows]) for name in BASE}
    for a, b in PRODUCTS:
        cols[f"{a}*{b}"] = [x * y for x, y in zip(cols[a], cols[b])]
    return cols


def scores(cols, weights, n):
    return [sum(w * cols[k][i] for k, w in weights.items() if k in cols) for i in range(n)]


def pair_accuracy(rows, cols, weights):
    """(all, top) share of shop pairs a score orders as the board does."""
    s = scores(cols, weights, len(rows))
    right = total = right_top = total_top = 0
    for i, j in itertools.combinations(range(len(rows)), 2):
        if s[i] == s[j]:
            continue
        ok = (s[i] > s[j]) == (rows[i]["rank"] < rows[j]["rank"])
        right, total = right + ok, total + 1
        if rows[i]["rank"] <= TOP and rows[j]["rank"] <= TOP:
            right_top, total_top = right_top + ok, total_top + 1
    return (right / total if total else 0.0), (right_top / total_top if total_top else 0.0)


def evaluate(panel, weights):
    if not panel:
        return {"all": 0.0, "top": 0.0}
    acc = [pair_accuracy(rows, columns(rows), weights) for _, rows in panel]
    return {"all": round(sum(a for a, _ in acc) / len(acc), 4), "top": round(sum(t for _, t in acc) / len(acc), 4)}


def fit_linear(panel, trials=1500, seed=7):
    """v1's family on the engineered features: random feature subsets and positive weights, best on training hours."""
    rng = random.Random(seed)
    sample = panel[:: max(1, len(panel) // 12)]               # a dozen training hours keeps the search quick
    best, best_score = None, (-1, -1)
    for _ in range(trials):
        keys = rng.sample(FEATURES, rng.choice((2, 3, 4)))
        raw = [rng.random() for _ in keys]
        sign = {k: (-1 if k in ("stock_units", "stock_cost") else 1) for k in keys}
        weights = {k: round(sign[k] * v / sum(raw), 3) for k, v in zip(keys, raw)}
        got = evaluate(sample, weights)
        if (got["top"], got["all"]) > best_score:
            best, best_score = weights, (got["top"], got["all"])
    return best


def fit_logistic(panel, epochs=60, rate=0.5, l2=1e-3, seed=7):
    """Pairwise logistic ranking: P(i above j) = sigmoid(w . (x_i - x_j)), top-15 pairs weighted 3x."""
    rng = random.Random(seed)
    pairs = []
    for _, rows in panel:
        cols = columns(rows)
        vec = [[cols[k][i] for k in FEATURES] for i in range(len(rows))]
        for i, j in itertools.combinations(range(len(rows)), 2):
            if rows[i]["rank"] == rows[j]["rank"]:
                continue
            hi, lo = (i, j) if rows[i]["rank"] < rows[j]["rank"] else (j, i)
            weight = 3.0 if rows[hi]["rank"] <= TOP and rows[lo]["rank"] <= TOP else 1.0
            pairs.append(([a - b for a, b in zip(vec[hi], vec[lo])], weight))
    if not pairs:
        return None
    if len(pairs) > 40_000:
        pairs = rng.sample(pairs, 40_000)
    w = [0.0] * len(FEATURES)
    for _ in range(epochs):
        grad = [0.0] * len(FEATURES)
        total = 0.0
        for diff, weight in pairs:
            z = sum(a * b for a, b in zip(w, diff))
            p = 1 / (1 + math.exp(-max(-30, min(30, z))))
            for k, d in enumerate(diff):
                grad[k] += weight * (p - 1) * d
            total += weight
        w = [wk - rate * (g / total + l2 * wk) for wk, g in zip(w, grad)]
    norm = sum(abs(x) for x in w) or 1.0
    return {k: round(v / norm, 3) for k, v in zip(FEATURES, w) if abs(v / norm) >= 0.005}


def select(panel, current, split=0.7):
    """Fit on the earlier hours, judge everything on the later ones, adopt only a clear held-out win."""
    panel = [p for p in panel if len(p[1]) >= 10]
    if len(panel) < 6:
        return None
    cut = max(3, int(len(panel) * split))
    train, test = panel[:cut], panel[cut:]
    candidates = {"current": current}
    linear = fit_linear(train)
    if linear:
        candidates["linear"] = linear
    logistic = fit_logistic(train)
    if logistic:
        candidates["logistic"] = logistic
    held = {name: evaluate(test, w) for name, w in candidates.items()}
    best = max(held, key=lambda n: (held[n]["top"], held[n]["all"]))
    base = held["current"]
    adopt = (best != "current" and held[best]["top"] >= base["top"] + ADOPT_MARGIN
             and held[best]["all"] >= base["all"] - 0.02)
    return {"candidates": {n: {"weights": candidates[n], **held[n]} for n in candidates}, "best": best,
            "adopt": adopt, "weights": candidates[best] if adopt else current,
            "train_hours": len(train), "test_hours": len(test), "shops": len(panel[-1][1])}


# --- the panel

def _nearest(series, t, tolerance):
    """The (ts, body) in a time-sorted list closest to t within tolerance, else None."""
    if not series:
        return None
    keys = [ts for ts, _ in series]
    k = bisect.bisect_left(keys, t)
    best = min((series[i] for i in (k - 1, k) if 0 <= i < len(series)), key=lambda item: abs(item[0] - t))
    return best if abs(best[0] - t) <= tolerance else None


def build_panel(db, snapshots_path, since, until, step=3600):
    """[(t, rows)] hourly: rank from the rank snapshots, cash/book/stock from board3, ledger counts from events."""
    ranks = []
    with open(snapshots_path, encoding="utf-8") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("round") == 4 and since - 3600 <= d.get("at", 0) <= until:
                ranks.append((d["at"], {v["name"]: v.get("rank") for v in (d.get("shops") or {}).values()
                                        if isinstance(v, dict) and type(v.get("rank")) is int}))
    ranks.sort(key=lambda x: x[0])
    boards = [(ts, {s["name"]: s for s in body.get("shops") or []})
              for ts, body in db.execute("select ts, body from snapshots where kind='board3' and ts>=? and ts<=? "
                                         "order by ts", (since - DAY - 3600, until)).fetchall()
              for body in [json.loads(body)]]
    names = dict(db.execute("select url, name from shop_urls").fetchall())
    settles = collections.defaultdict(list)          # name -> [(ts, buyer)]
    for ts, raw in db.execute("select ts, data from events where kind='settle' and ts<=? order by seq", (until,)):
        d = json.loads(raw)
        shop = str(d.get("shop") or "").rstrip("/")
        settles[names.get(shop, shop)].append((ts, d.get("buyer")))
    panel = []
    t = since
    while t <= until:
        r, b, b_day = _nearest(ranks, t, 1800), _nearest(boards, t, 1800), _nearest(boards, t - DAY, 3 * 3600)
        if r and b:
            rows = []
            for name, rank in r[1].items():
                g = b[1].get(name)
                if not g:
                    continue
                own = settles.get(name, ())
                recent = [x for x in own if t - DAY <= x[0] <= t]
                units = g.get("stock_units") or 0
                before = (b_day[1].get(name) or {}).get("profit") if b_day else None
                rows.append({"name": name, "rank": rank, "cash": g.get("profit") or 0, "book": g.get("book") or 0,
                             "stock_units": units, "stock_cost": g.get("stock_cost") or 0,
                             "cash_24h": (g.get("profit") or 0) - before if isinstance(before, (int, float)) else 0,
                             "settles": sum(1 for x in own if x[0] <= t), "settles_24h": len(recent),
                             "buyers_24h": len({x[1] for x in recent if x[1]}),
                             "turnover": len(recent) / (units + 1)})
            if len(rows) >= 10:
                panel.append((t, rows))
        t += step
    return panel
