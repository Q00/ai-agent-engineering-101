#!/usr/bin/env python3
"""What the village will need next (user 11-27 00:10 KST: households have monthly money, things that run out and wear
out, homes far or near, weather, memory and neighbours: "이런것도 모두 고려하란 말이야").

A game day is one real hour (village snapshots), so a household's repurchase cycle is measurable: per category (catalog
leaf) the median gap between its own purchases (11-24..26: tea/coffee ~4 h, grains ~4 h, side dishes 11.5 h, vegetables
12.5 h, fish 14.7 h, kimchi 17.7 h, eggs 21.6 h). For every household and category it bought before:

    due     = last purchase + its own median gap (2+ gaps) or the median gap of its household type
    hazard  = how close it is to running out in the next H hours (0 before due - H, rising to 1 at due, stays 1 after)
    come    = the chance it is in town: its village's turnout in this weather (shrunk toward the village average, few
              observations), x 1.23 on paydays (market deals +23%)
    demand  = sum over households of hazard x come, per category, spread over our SKUs of that category by their
              market share in the last 24 h

Writes state/needs.json: {"built_at", "horizon_h", "weather", "payday", "sku": {sku: expected market units in H h},
"due": {customer: [sku, ...]}}. ops/depth.py flow targets read "sku" (forward demand x our share) and ops/customers.py
puts "due" items first in each customer's suggestions. Read-only on the market; no LLM.

    .venv/bin/python ops/needs.py            build and print the top expected SKUs
"""
import bisect
import json
import sqlite3
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

H = 3.0          # hours ahead
PAYDAY_LIFT = 1.23


def household(f):
    f = f or ""
    return "1인" if f == "혼자 거주" else "2인" if f == "배우자와 거주" else "자녀가족" if "자녀" in f and "배우자" in f else "기타"


def build(cfg, now=None):
    now = now or time.time()
    db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    try:
        cat = {r["sku"]: dict(r) for r in db.execute("select sku, leaf, kind from catalog")}
        pers = {}
        try:
            pers = {r["name"]: household(r["family_type"]) for r in db.execute("select name, family_type from customer_persona")}
        except sqlite3.Error:
            pass
        lives = {r["name"]: r["lives_in"] for r in db.execute("select name, lives_in from customer_profile")}
        buys = defaultdict(list)
        mkt24 = Counter()
        for r in db.execute("select ts, data from ledger where kind='settle' and round>=4 order by ts"):
            d = json.loads(r["data"] or "null") or {}
            c = cat.get(d.get("sku")) or {}
            if d.get("buyer") and c.get("leaf"):
                buys[(d["buyer"], c["leaf"])].append(r["ts"])
            if r["ts"] >= now - 86400 and d.get("sku"):
                mkt24[d["sku"]] += 1
        # repurchase gaps: own, and by household type
        own, typ = {}, defaultdict(list)
        for (b, leaf), ts in buys.items():
            gaps = [(y - x) / 3600 for x, y in zip(ts, ts[1:]) if y - x > 600]
            if len(gaps) >= 2:
                own[(b, leaf)] = statistics.median(gaps)
            typ[(pers.get(b, "기타"), leaf)] += gaps
        typ_med = {k: statistics.median(v) for k, v in typ.items() if len(v) >= 5}
        leaf_med = {}
        lg = defaultdict(list)
        for (h, leaf), v in typ.items():
            lg[leaf] += v
        leaf_med = {leaf: statistics.median(v) for leaf, v in lg.items() if len(v) >= 5}
        # village turnout by weather (customer_presence x village), shrunk toward the village's overall rate
        vil = [(r["ts"], json.loads(r["data"])) for r in db.execute("select ts, data from village order by ts")]
        cur = vil[-1][1] if vil else {}
        weather, payday = cur.get("weather"), bool(cur.get("payday"))
        homes = Counter(v for v in lives.values() if v)
        vt = [t for t, _ in vil]
        import bisect
        seen_w, seen_all, n_w, n_all = Counter(), Counter(), 0, 0
        last_ts = None
        for r in db.execute("select ts, lives_in from customer_presence order by ts"):
            if r["ts"] != last_ts:
                last_ts = r["ts"]
                i = bisect.bisect_right(vt, r["ts"]) - 1
                w = vil[i][1].get("weather") if i >= 0 else None
                n_all += 1
                n_w += w == weather
            seen_all[r["lives_in"]] += 1
            if i >= 0 and vil[i][1].get("weather") == weather:
                seen_w[r["lives_in"]] += 1
        k = 20.0                                          # shrinkage weight in snapshots
        come = {}
        for v, n in homes.items():
            base = seen_all[v] / max(n_all, 1) / n if n_all else 0.2
            wr = seen_w[v] / max(n_w, 1) / n if n_w else base
            come[v] = (n_w * wr + k * base) / (n_w + k) * (PAYDAY_LIFT if payday else 1.0)
        # demand per leaf, and each customer's due SKUs, as of time t (only purchases before t count)
        def forecast(t):
            ld, dl = Counter(), defaultdict(list)
            for (b, leaf), ts_all in buys.items():
                ts = [x for x in ts_all if x < t]
                if not ts:
                    continue
                gap = own.get((b, leaf)) or typ_med.get((pers.get(b, "기타"), leaf)) or leaf_med.get(leaf)
                if not gap:
                    continue
                left = (ts[-1] + gap * 3600 - t) / 3600
                hz = 1.0 if left <= 0 else max(0.0, 1 - left / H)
                if left < -3 * gap:                       # long overdue: probably buys elsewhere or stopped
                    hz *= 0.3
                if hz <= 0:
                    continue
                ld[leaf] += hz * come.get(lives.get(b), 0.2)
                if hz >= 0.5:
                    dl[b].append(leaf)
            return ld, dl
        leaf_demand, due_leaves = forecast(now)
        # calibration: the same forecast made H hours ago against what the market really sold since (per leaf,
        # shrunk toward the overall ratio), so "expected units" means units
        back, _ = forecast(now - H * 3600)
        actual = Counter()
        for r in db.execute("select data from ledger where kind='settle' and round>=4 and ts>=? and ts<?", (now - H * 3600, now)):
            d = json.loads(r["data"] or "null") or {}
            leaf = (cat.get(d.get("sku")) or {}).get("leaf")
            if leaf:
                actual[leaf] += 1
        g = sum(actual.values()) / max(sum(back.values()), 1e-9)
        calib = {}
        for leaf, v in leaf_demand.items():
            pr = back.get(leaf, 0)
            calib[leaf] = (actual.get(leaf, 0) + 5 * g) / (pr + 5) if pr else g
            leaf_demand[leaf] = v * calib[leaf]
        by_leaf = defaultdict(list)
        for s, n in mkt24.items():
            leaf = (cat.get(s) or {}).get("leaf")
            if leaf:
                by_leaf[leaf].append((s, n))
        # 11-27 00:30 (user: "주말 품목도 넣어줘"): some SKUs sell more on the game's weekend (11-24..26: 포기김치 3kg x2.1,
        # 삼겹살 x1.4, 쌀 5kg x1.3, 고등어 x1.2). A game day is a real hour, so the horizon spans H game days: each SKU's
        # demand is scaled by its weekend lift for the share of the horizon that falls on Saturday or Sunday.
        days = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]
        parts = ["이른 아침", "아침", "오전", "점심 무렵", "오후", "저녁", "밤"]
        wk, wd_ = Counter(), Counter()
        for r in db.execute("select ts, data from ledger where kind='settle' and round>=4"):
            d = json.loads(r["data"] or "null") or {}
            i = bisect.bisect_right(vt, r["ts"]) - 1
            if i < 0 or not d.get("sku"):
                continue
            (wk if vil[i][1].get("weekday") in ("토요일", "일요일") else wd_)[d["sku"]] += 1
        W, D = max(sum(wk.values()), 1), max(sum(wd_.values()), 1)
        lift = {k: min(2.0, max(0.7, ((wk[k] + 2) / W) / ((wd_[k] + 2 * D / W) / D))) for k in wk if wk[k] >= 8}
        try:
            di = days.index(cur.get("weekday"))
            left_today = 1 - (parts.index(cur.get("part")) + 0.5) / len(parts) if cur.get("part") in parts else 0.5
        except ValueError:
            di, left_today = 0, 0.5
        span, t, frac = [], 0.0, 0.0
        while t < H:
            take = min(left_today if not span else 1.0, H - t)
            span.append((days[(di + len(span)) % 7], take))
            t += take
        weekend_frac = sum(x for dname, x in span if dname in ("토요일", "일요일")) / H
        sku = {}
        top_of_leaf = {}
        for leaf, L in by_leaf.items():
            tot = sum(n for _, n in L)
            L.sort(key=lambda x: -x[1])
            top_of_leaf[leaf] = [s for s, _ in L[:2]]
            for s, n in L:
                m = 1 + weekend_frac * (lift.get(s, 1.0) - 1)
                sku[s] = round(leaf_demand.get(leaf, 0) * n / tot * m, 2)
        due = {b: [s for leaf in leaves for s in top_of_leaf.get(leaf, [])[:1]][:4] for b, leaves in due_leaves.items()}
        out = {"built_at": int(now), "horizon_h": H, "weather": weather, "payday": payday, "calib_global": round(g, 3),
               "weekday": cur.get("weekday"), "weekend_frac": round(weekend_frac, 2),
               "weekend_lift": {k: round(v, 2) for k, v in sorted(lift.items(), key=lambda x: -x[1])[:15]},
               "come": {v: round(x, 3) for v, x in come.items()}, "sku": sku, "due": due}
    finally:
        db.close()
    p = cfg["dir"] / "state" / "needs.json"
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)
    return out


if __name__ == "__main__":
    cfg = S.config()
    o = build(cfg)
    names = {}
    try:
        db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
        names = {r[0]: r[1] for r in db.execute("select sku, name from catalog")}
    except sqlite3.Error:
        pass
    print(f"weather {o['weather']} payday {o['payday']} turnout {o['come']}")
    for s, v in sorted(o["sku"].items(), key=lambda x: -x[1])[:15]:
        print(f"  {v:5.1f}  {(names.get(s) or s)[:30]}")
    print(f"{len(o['due'])} customers due for something in {o['horizon_h']} h")
