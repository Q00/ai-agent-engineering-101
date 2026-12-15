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
import math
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


PAYDAY_MOD = (30, 25)    # game day number % 30 == 25: paydays seen on days 498775 and 498805 (village snapshots)


def day_factors(db, vil):
    """11-27 (user: "1시간이 하루, 월급날에는 구매양이 많아진다"): market deals per game day by what that day was, as
    lifts over a normal day, each shrunk toward 1 with K normal-day weights because there are few such days:
    payday (2 seen: 136 and 73 deals vs 87 normal), the day after payday (116, 95), and the weather (5-minute bins:
    snow 5.7 deals vs 7.2 clear). Market days (every 5th day) showed 0.94 and are not used. Time of day was checked and
    is flat (thirds of the game day 35/33/32 %, no category differs, customers come at random times), so no profile."""
    import bisect
    vt = [t for t, _ in vil]
    if len(vil) < 50:
        return {"payday": 1.0, "after_payday": 1.0, "weather": {}}
    deals = sorted(r[0] for r in db.execute("select ts from ledger where kind='settle' and round>=4 and ts>=?", (vt[0],)))
    per_day, flags, wbin = Counter(), {}, defaultdict(list)
    for t in deals:
        i = bisect.bisect_right(vt, t) - 1
        if i >= 0:
            per_day[vil[i][1].get("day")] += 1
    for (t, v), (t2, _) in zip(vil, vil[1:]):
        flags[v.get("day")] = v
        if t2 - t <= 420:
            n = bisect.bisect_left(deals, t2) - bisect.bisect_left(deals, t)
            wbin[v.get("weather")].append(n / ((t2 - t) / 300))
    days = sorted(per_day)[1:-1]                       # whole days only
    pay = {d for d in days if (flags.get(d) or {}).get("payday")}
    after = {d + 1 for d in pay if d + 1 in per_day}
    normal = [per_day[d] for d in days if d not in pay and d not in after]
    base = statistics.mean(normal) if normal else 1.0
    K = 3.0

    def lift(xs):
        return (sum(x / base for x in xs) + K) / (len(xs) + K) if base else 1.0
    allw = [x for v in wbin.values() for x in v]
    wbase = statistics.mean(allw) if allw else 1.0
    weather = {w: round((sum(v) / wbase + 36 * 1.0) / (len(v) + 36), 3) for w, v in wbin.items() if w}   # 36 bins = 3 days
    return {"payday": round(lift([per_day[d] for d in pay]), 3), "after_payday": round(lift([per_day[d] for d in after]), 3),
            "weather": weather}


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
            come[v] = (n_w * wr + k * base) / (n_w + k)       # payday/weather: day factors below (11-27)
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
        df = day_factors(db, vil)

        def horizon_factor(t_from):
            """Mean day factor over the H game days after t_from (one game day = one real hour)."""
            i = bisect.bisect_right(vt, t_from) - 1
            v = vil[i][1] if i >= 0 else cur
            d0 = v.get("day") or 0
            wf = (df["weather"] or {}).get(v.get("weather"), 1.0)
            f = 0.0
            for j in range(int(math.ceil(H))):
                d = d0 + j
                x = df["payday"] if d % PAYDAY_MOD[0] == PAYDAY_MOD[1] else df["after_payday"] if (d - 1) % PAYDAY_MOD[0] == PAYDAY_MOD[1] else 1.0
                f += x * min(1.0, H - j)
            return f / H * wf
        # calibration: the same forecast made H hours ago against what the market really sold since (per leaf,
        # shrunk toward the overall ratio), so "expected units" means units
        back, _ = forecast(now - H * 3600)
        actual = Counter()
        for r in db.execute("select data from ledger where kind='settle' and round>=4 and ts>=? and ts<?", (now - H * 3600, now)):
            d = json.loads(r["data"] or "null") or {}
            leaf = (cat.get(d.get("sku")) or {}).get("leaf")
            if leaf:
                actual[leaf] += 1
        fb, fn = horizon_factor(now - H * 3600), horizon_factor(now)
        back = Counter({k: v * fb for k, v in back.items()})   # what that window's days did, so calibration keeps the rest
        g = sum(actual.values()) / max(sum(back.values()), 1e-9)
        calib = {}
        for leaf, v in leaf_demand.items():
            pr = back.get(leaf, 0)
            calib[leaf] = (actual.get(leaf, 0) + 5 * g) / (pr + 5) if pr else g
            leaf_demand[leaf] = v * calib[leaf] * fn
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
        # 11-27 (user: "월급날 전에 재고 미리 준비"): when the next payday starts (one game day = one real hour; the
        # current day's first snapshot + days to go x the median day length), and each SKU's payday lift: market sales
        # on payday and the day after vs normal days, shrunk toward 1 with 2 normal-day weights, kept in [1, 2] (11-25/26:
        # eggs x1.43, ssam x1.65, water x1.64, rice 2 kg x1.42, kimchi x1.21). ops/depth.py buys ahead with it.
        d0 = cur.get("day") or 0
        d_start = next((t for t, v in vil if v.get("day") == d0), now)
        dstarts = {}
        for t, v in vil:
            dstarts.setdefault(v.get("day"), t)
        ks = sorted(dstarts)
        lens = [dstarts[b] - dstarts[a] for a, b in zip(ks, ks[1:]) if b == a + 1]
        dlen = statistics.median(lens) if lens else 3600.0
        nxt = d0 + ((PAYDAY_MOD[1] - d0) % PAYDAY_MOD[0])
        next_payday_ts = d_start + (nxt - d0) * dlen
        pdays = {d for d in dstarts if d % PAYDAY_MOD[0] == PAYDAY_MOD[1]}
        pdays |= {d + 1 for d in pdays}
        sku_day = defaultdict(Counter)
        for r in db.execute("select ts, data from ledger where kind='settle' and round>=4 and ts>=?", (vt[0] if vt else 0,)):
            dd = json.loads(r["data"] or "null") or {}
            i = bisect.bisect_right(vt, r["ts"]) - 1
            if i >= 0 and dd.get("sku"):
                sku_day[vil[i][1].get("day")][dd["sku"]] += 1
        whole = sorted(sku_day)[1:-1]
        pd_ = [d for d in whole if d in pdays]
        nd_ = [d for d in whole if d not in pdays]
        payday_lift = {}
        if pd_ and nd_:
            tot_n = Counter()
            for d in nd_:
                tot_n.update(sku_day[d])
            for s_, n_ in tot_n.items():
                base_ = n_ / len(nd_)
                if base_ < 0.5:
                    continue
                pay_ = sum(sku_day[d][s_] for d in pd_) / len(pd_)
                m_ = (pay_ / base_ * len(pd_) + 2 * 1.0) / (len(pd_) + 2)
                m_ = max(1.0, min(2.0, m_))
                if m_ >= 1.05:
                    payday_lift[s_] = round(m_, 2)
        out = {"built_at": int(now), "horizon_h": H, "weather": weather, "payday": payday, "calib_global": round(g, 3),
               "next_payday_ts": int(next_payday_ts), "day_len_s": round(dlen, 1), "payday_lift": payday_lift,
               "weekday": cur.get("weekday"), "weekend_frac": round(weekend_frac, 2),
               "weekend_lift": {k: round(v, 2) for k, v in sorted(lift.items(), key=lambda x: -x[1])[:15]},
               "come": {v: round(x, 3) for v, x in come.items()}, "day_factors": df, "horizon_factor": round(fn, 3),
               "back_factor": round(fb, 3), "next_payday_day": (cur.get("day") or 0) + ((PAYDAY_MOD[1] - (cur.get("day") or 0)) % PAYDAY_MOD[0]),
               "sku": sku, "due": due}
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
