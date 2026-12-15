#!/usr/bin/env python3
"""Board analyst: what the market board's private scorer rewards, refit from every board snapshot (user 11-26 07:30).

    .venv/bin/python ops/board_model.py           refit and print the model (needs numpy in .venv)
    .venv/bin/python ops/board_model.py --write   also write state_dir/board_model.json (watch: every 3 h)

The board order comes from MARKET_SCORER (private; Q00/agent-market server.py ranked_view). logs/board.jsonl has every
shop's rank, chain cash, shelf and alive flag every 10 minutes. For each snapshot this builds ~40 features per shop from
public data (ledger, chain, forum), turns each into a percentile inside the snapshot (Round 3's board mixed
percentiles), and fits a pairwise logistic model: which weighted sum of percentiles orders the shops. Trained on the
older two thirds, checked on the newest third.

Outputs: holdout pair accuracy and how often the model names the true #1; the weights; for us vs the #1 shop each
feature's contribution to the gap (where we lose); order flips between consecutive snapshots with no public change
for either shop (the hidden term's share). The strategist and the director read this (brain.facts "board_model").
"""
import argparse
import bisect
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402

NEG = re.compile(r'못 ?받|거절|실패|불만|짧|부족|오류|안 ?돼|안 ?됐|비싸|속았|틀렸|달랐|주의|조심|문제|불친절|tx not found|unit_in_stock|환불')
POS = re.compile(r'만족|좋았|좋아요|추천|친절|저렴|싸게|잘 ?샀|믿을|빠르|정확|정직|괜찮|감사')
SKIP = ("snap", "ts", "name", "rank", "student")
# direction per item: +1 more is better, -1 less is better (stored-negative items like expired are already 'more = fewer')
ORIENT = {"cash": 1, "networth": 1, "stock_cost": -1, "lots": -1, "shelf": -1, "supply": -1, "expired": 1, "margin": 1,
          "return_on_supply": 1, "deals_24h": 1, "deals_6h": 1, "rev_6h": 1, "price_to_list": 1, "gross_profit": 1,
          "grade_c": 1, "own_dislikes": 1, "neg": 1, "customers": 1, "alive": 1}
ACTIONABLE = {"cash", "stock_cost", "networth", "shelf", "lots", "supply", "expired", "margin", "return_on_supply", "deals_6h",
              "rev_6h", "deals_1h", "deals_24h", "gross_profit"}


def forum_posts(cfg):
    """All Round 4 posts, cached in state_dir/forum_r4.jsonl and topped up with since=<last id>. Votes are as of the fetch."""
    p = cfg["state_dir"] / "forum_r4.jsonl"
    posts = market_db.jsonl(p)
    since = max((x["id"] for x in posts), default=1)
    new = []
    for _ in range(200):
        _, page, _ = S.fetch(f"{cfg['market']}/api/forum?since={since}&limit=100", timeout=30)
        if not isinstance(page, list) or not page:
            break
        new += [x for x in page if x.get("round") == 4]
        since = max(x["id"] for x in page)
        if len(page) < 100:
            break
    if new:
        with open(p, "a", encoding="utf-8") as f:
            for x in new:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
    return posts + new


def features(cfg):
    snaps = [json.loads(x) for x in (cfg["dir"] / "logs" / "board.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    db = market_db.connect(cfg)
    try:
        cat = {r["sku"]: r["list_price"] or 0 for r in db.execute("select sku, list_price from catalog")}
        url2name, joined = {}, {}
        for r in db.execute("select ts, data from ledger where kind='join'"):
            d = json.loads(r["data"] or "null") or {}
            if d.get("role") == "shop":
                if d.get("url"):
                    url2name[S.norm_url(d["url"])] = d.get("name")
                joined.setdefault(d.get("name"), r["ts"])
        mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
        ev, unit_cost = [], {}
        for r in db.execute("select ts, kind, data from ledger where round>=4 and kind in ('settle','supply','expire','grant') order by seq"):
            d = json.loads(r["data"] or "null") or {}
            if r["kind"] == "settle":
                u = S.norm_url(d.get("shop"))
                ev.append((r["ts"], cfg["name"] if u in mine else url2name.get(u), "settle", d))
            else:
                ev.append((r["ts"], d.get("shop"), r["kind"], d))
                if r["kind"] == "supply":
                    for u in d.get("units") or []:
                        unit_cost[u] = (d.get("total") or 0) / max(len(d["units"]), 1)
        times = [r[0] for r in db.execute("select distinct ts from shops order by ts")]

        def stock_at(t):
            i = bisect.bisect_right(times, t + 60) - 1
            return {r["name"]: json.loads(r["stock"] or "{}") for r in db.execute("select name, stock from shops where ts=?", (times[max(i, 0)],))}

        posts = forum_posts(cfg)
        names_all = sorted({x["name"] for s in snaps for x in s["shops"]}, key=len, reverse=True)
        evts = [e[0] for e in ev]
        rows = []
        for si, s in enumerate(snaps):
            T = s["ts"]
            st = stock_at(T)
            a = defaultdict(lambda: defaultdict(float))
            buyers = defaultdict(lambda: defaultdict(int))
            held = defaultdict(set)
            for ts, sh, k, d in ev[:bisect.bisect_right(evts, T)]:
                x = a[sh]
                if k == "settle":
                    p = int(d.get("amount") or 0)
                    x["deals"] += 1; x["revenue"] += p; x["net_in"] += p - p // 100 - 210
                    x["cust_gain"] += cat.get(d.get("sku"), 0) - p
                    x["list_sold"] += cat.get(d.get("sku"), 0)
                    x["cogs"] += unit_cost.get(d.get("unit"), 0)
                    x["grade_c"] += d.get("grade") == "C"
                    x["warranty"] += bool(d.get("warranty_hours"))
                    buyers[sh][d.get("buyer")] += 1
                    held[sh].discard(d.get("unit"))
                    for w, sec in (("24h", 86400), ("6h", 21600), ("1h", 3600)):
                        if ts >= T - sec:
                            x["deals_" + w] += 1; x["rev_" + w] += p
                elif k == "supply":
                    x["supply"] += int(d.get("total") or 0); x["lots"] += 1
                    held[sh].update(d.get("units") or [])
                elif k == "expire":
                    x["expired"] += int(d.get("cost") or 0)
                    for u in d.get("units") or []:
                        held[sh].discard(u)
                elif k == "grant" and d.get("why") != "start":
                    x["grants"] += int(d.get("credits") or 0)
            fo = defaultdict(lambda: defaultdict(float))
            for p in posts:
                if p["ts"] > T:
                    continue
                if p["role"] == "shop":
                    f = fo[p["author"]]; f["own_posts"] += 1; f["own_likes"] += p.get("likes", 0); f["own_dislikes"] += p.get("dislikes", 0)
                else:
                    t = p["text"]
                    for n in names_all:
                        if n in t:
                            t = t.replace(n, " ")
                            f = fo[n]; f["mentions"] += 1; f["neg"] += bool(NEG.search(p["text"])); f["pos"] += bool(POS.search(p["text"]))
            for x in s["shops"]:
                n = x["name"]
                if x.get("rank") is None or x.get("cash") is None:
                    continue
                g, f, b = a[n], fo[n], buyers[n]
                sc = sum(unit_cost.get(u, 0) for u in held[n])
                rows.append({"snap": si, "ts": T, "name": n, "rank": x["rank"], "student": bool(x.get("student")),
                             "cash": x["cash"], "stock_cost": sc, "networth": x["cash"] + sc, "shelf": sum((st.get(n) or {}).values()),
                             "alive": 1.0 if x.get("alive", True) else 0.0, "hours": (T - joined.get(n, T)) / 3600,
                             "customers": len(b), "repeat": sum(1 for v in b.values() if v > 1),
                             "deals": g["deals"], "revenue": g["revenue"], "net_in": g["net_in"], "cust_gain": g["cust_gain"],
                             "gross_profit": g["net_in"] - g["cogs"], "margin": (g["net_in"] - g["cogs"]) / g["revenue"] if g["revenue"] else 0.0,
                             "price_to_list": g["revenue"] / g["list_sold"] if g["list_sold"] else 0.0,
                             "return_on_supply": (x["cash"] + sc - 5e6) / max(g["supply"], 1e4),
                             "supply": g["supply"], "lots": g["lots"], "expired": -g["expired"], "grade_c": -g["grade_c"], "warranty": g["warranty"],
                             "grants": -g["grants"], "deals_24h": g["deals_24h"], "deals_6h": g["deals_6h"], "deals_1h": g["deals_1h"],
                             "rev_24h": g["rev_24h"], "rev_6h": g["rev_6h"], "rev_1h": g["rev_1h"],
                             "own_posts": f["own_posts"], "own_likes": f["own_likes"], "own_dislikes": -f["own_dislikes"],
                             "mentions": f["mentions"], "neg": -f["neg"], "pos": f["pos"]})
    finally:
        db.close()
    return rows


def pct_matrix(rs, feats):
    M = np.array([[float(r[k]) for k in feats] for r in rs])
    n = len(rs)
    out = np.zeros_like(M)
    for j in range(M.shape[1]):
        v = M[:, j]
        out[:, j] = [((v < x).sum() + 0.5 * ((v == x).sum() - 1)) / max(n - 1, 1) for x in v]
    return out


def fit_pairs(D, Y, l2=1e-2, it=60):
    w = np.zeros(D.shape[1])
    for _ in range(it):
        p = 1 / (1 + np.exp(-D @ w))
        g = D.T @ (p - Y) / len(Y) + l2 * w
        H = (D * (p * (1 - p))[:, None]).T @ D / len(Y) + l2 * np.eye(D.shape[1])
        w -= np.linalg.solve(H, g)
    return w


def model(cfg, rows=None):
    rows = rows or features(cfg)
    # 11-26 (user: "각 항목별 순위에 대한 백분율 가중합"): each item is turned so that a higher percentile is better
    # (ORIENT), then weighted with weights >= 0 that sum to 1, like Round 3's board; items whose weight would be negative
    # are dropped and the fit repeated. Same accuracy as the free fit, every weight readable.
    feats = [k for k in ORIENT if k in rows[0]]
    snaps = sorted({r["snap"] for r in rows})
    by = {s: [r for r in rows if r["snap"] == s] for s in snaps}
    P = {s: pct_matrix([dict(r, **{k: ORIENT[k] * r[k] for k in feats}) for r in by[s]], feats) for s in snaps}
    cut = snaps[int(len(snaps) * 2 / 3)]

    def pairs(keep):
        D, Y = [], []
        for s in snaps:
            if not keep(s):
                continue
            rk = np.array([r["rank"] for r in by[s]])
            i, j = np.triu_indices(len(rk), 1)
            D.append(P[s][i] - P[s][j]); Y.append((rk[i] < rk[j]).astype(float))
        return np.vstack(D), np.concatenate(Y)

    def nonneg(D, Y):
        cols = list(range(len(feats)))
        for _ in range(30):
            w_ = fit_pairs(D[:, cols], Y)
            if (w_ >= 0).all():
                break
            cols = [c for c, v in zip(cols, w_) if v >= 0]
        full = np.zeros(len(feats))
        full[cols] = np.maximum(w_, 0)
        return full / max(full.sum(), 1e-9)

    Dtr, Ytr = pairs(lambda s: s < cut)
    Dte, Yte = pairs(lambda s: s >= cut)
    w = nonneg(Dtr, Ytr)
    acc = lambda D, Y: float((((D @ w) > 0) == (Y > 0.5)).mean())
    top_hits = sum(int(by[s][int(np.argmax(P[s] @ w))]["rank"] == 1) for s in snaps if s >= cut)
    wfull = nonneg(*pairs(lambda s: True))
    last = snaps[-1]
    rs = by[last]
    first = next(r for r in rs if r["rank"] == 1)
    me = next((r for r in rs if r["name"] == cfg["name"]), None)
    gap = []
    if me:
        i1, im = rs.index(first), rs.index(me)
        gap = sorted(({"feature": k, "contribution": round(float(wfull[j] * (P[last][im, j] - P[last][i1, j])), 3),
                       "ours": round(float(me[k]), 3), "first": round(float(first[k]), 3)} for j, k in enumerate(feats)),
                     key=lambda x: x["contribution"])
    # every shop: the features that cost it most against the shop one place above and against #1 (the info desk's diagnosis)
    order = sorted(rs, key=lambda r: r["rank"])
    score = P[last] @ wfull
    per_shop = {}
    for k_, r in enumerate(order):
        i = rs.index(r)
        def lose(j_other):
            o = rs[j_other]
            # only what a shop can change and where the direction makes sense (11-26: "fewer dislikes loses" and a sealed
            # shop's 0 price-to-list are fit artefacts, not advice)
            c = [(float(wfull[j] * (P[last][i, j] - P[last][j_other, j])), f) for j, f in enumerate(feats) if f in ACTIONABLE]
            return [{"feature": f, "contribution": round(v, 3), "yours": round(float(r[f]), 3), "theirs": round(float(o[f]), 3)}
                    for v, f in sorted(c) if v < 0][:5]
        above = rs.index(order[k_ - 1]) if k_ > 0 else None
        per_shop[r["name"]] = {"rank": r["rank"], "model_score": round(float(score[i]), 3),
                               "model_place": int(1 + (score > score[i]).sum()),
                               "vs_above": {"shop": order[k_ - 1]["name"], "lose_on": lose(above)} if above is not None else None,
                               "vs_first": {"shop": first["name"], "lose_on": lose(rs.index(first))} if r is not first else None}
    # order flips with no public change for either shop: the hidden term's share
    flips = quiet = 0
    for s0, s1 in zip(snaps, snaps[1:]):
        A = {r["name"]: r for r in by[s0]}; B = {r["name"]: r for r in by[s1]}
        common = [n for n in A if n in B]
        for i, x in enumerate(common):
            for y in common[i + 1:]:
                if (A[x]["rank"] < A[y]["rank"]) != (B[x]["rank"] < B[y]["rank"]):
                    flips += 1
                    same = all(A[n][k] == B[n][k] for n in (x, y) for k in feats if not k.endswith(("_1h", "_6h", "_24h", "hours")))
                    quiet += same
    return {"at": int(time.time()), "snapshots": len(snaps), "shops": len(rs), "first": first["name"], "our_rank": me and me["rank"],
            "holdout_pair_accuracy": round(acc(Dte, Yte), 3), "train_pair_accuracy": round(acc(Dtr, Ytr), 3),
            "holdout_top1": f"{top_hits}/{len([s for s in snaps if s >= cut])}",
            "weights": sorted(({"feature": k, "w": round(float(v), 3), "better": "more" if ORIENT[k] > 0 else "less"} for k, v in zip(feats, wfull) if v > 0),
                              key=lambda x: -x["w"]),
            "scores": {r["name"]: round(float(score[rs.index(r)]), 3) for r in order},
            "where_we_lose_to_first": [g for g in gap if g["contribution"] < 0][:8],
            "where_we_win": [g for g in gap[::-1] if g["contribution"] > 0][:5],
            "flips": flips, "flips_with_no_public_change": quiet, "features": feats, "weights_all": {k: round(float(v), 3) for k, v in zip(feats, wfull)},
            "per_shop": per_shop,
            "read": ("score = sum of weight x percentile of the shop among all ranked shops in the snapshot, each item turned so "
                     "higher is better (ORIENT); weights >= 0 and sum to 1")}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    cfg = S.config()
    m = model(cfg)
    print(json.dumps(m, ensure_ascii=False, indent=1))
    if a.write:
        (cfg["state_dir"] / "board_model.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
