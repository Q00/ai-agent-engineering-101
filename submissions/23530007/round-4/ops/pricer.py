#!/usr/bin/env python3
"""The price controller: watches how prices and demand move, live, and moves our prices with them. Code, no model.

    python ops/pricer.py            one round now, printed (writes params.json and pricer.json)
    python ops/pricer.py --dry-run  what it would change

watch.py runs a round every PRICER_EVERY seconds. Two levels, both in ops/params.json, which the shop's own pricing
library (a2a_price) reads on every offer:

1. Per product group (price.adj.<group>, added to the multiplier of list price; -0.15 to +0.15), from the last 3 hours
   (ops/market_db.py price_view):
     sells well     8+ offers and 35%+ of them bought                   +0.02
     runs short     3+ requests we could not serve and less stock than 3 h of sales, or none left after 3+ sales   +0.02
     sells poorly   10+ offers, 12% or fewer bought, 2+ units on the shelf        -0.03
     spoils         a unit of the group expired in the last 6 hours              -0.02
     undercut       other shops sold 2+ of the group 10+ points of list cheaper and ours sell under 20%   -0.02
     no signal      back toward 0 by 0.01
   One step per group per 30 minutes.
2. The whole level, from the price test (customers are split by name: arm 0 at the level, arm 1 at the level minus
   price.arm_gap): once both arms have 60+ offers since the last level change, the arm that earned more per offer
   (wallet gain after fee and cost, counting offers that sold nothing as 0) by 15%+ pulls every base multiplier 0.02
   its way. At most once an hour.
Every change goes to logs/params.jsonl (role "pricer", with the numbers) and the round's view to pricer.json in the
operator's state directory (the app's dashboard shows it).
"""
import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402

PARAMS = OPS / "params.json"
ADJ_MIN, ADJ_MAX = -0.06, 0.06                  # 11-25: it had run to +-0.15 on noise (a 3 h window was counted again every 10 min)
GROUP_GAP = 5400                                 # a group moves once per 90 min, on offers made since the last move
GROUP_MIN_OFFERS = 15
LEVEL_DRIFT = 0.06                               # the level may move this far from where this pricer era started
LEVEL_GAP = 7200
LEVEL_MIN_OFFERS = 100
LEVEL_STEP = 0.02
LEVEL_KEYS = ("long_life.d14", "long_life.d5", "long_life.short", "fresh.A", "fresh.B", "fresh.C",
              "goods.A", "goods.B", "goods.C")


def group_moves(view, adj, last, now):
    """[(group, new adj, why)] from the 3-hour view."""
    out = []
    for g, x in view.items():
        if now - last.get(g, 0) < GROUP_GAP or (x.get("offers") or 0) < GROUP_MIN_OFFERS:
            continue
        a = float(adj.get(g, 0.0))
        conv, offers = x.get("conversion"), x.get("offers") or 0
        step, why = 0.0, []
        if offers >= 8 and conv is not None and conv >= 0.35:
            step += 0.02
            why.append(f"잘 팔림: 제안 {offers}건 중 {conv:.0%} 구매")
        held, sold = x.get("held") or 0, x.get("sold") or 0
        if ((x.get("unserved") or 0) >= 3 and held <= sold) or (held == 0 and sold >= 3):
            step += 0.02
            why.append(f"모자람: 3시간 판매 {sold}개, 남은 재고 {held}개, 못 판 요청 {x.get('unserved')}건")
        if offers >= 10 and conv is not None and conv <= 0.12 and (x.get("held") or 0) >= 2:
            step -= 0.03
            why.append(f"안 팔림: 제안 {offers}건 중 {conv:.0%} 구매, 재고 {x.get('held')}개")
        if (x.get("expired_6h") or 0) >= 1:
            step -= 0.02
            why.append(f"폐기 {x.get('expired_6h')}개(6시간)")
        os_, ofs = x.get("others_share"), x.get("offer_share")
        if (x.get("others_sold") or 0) >= 2 and os_ is not None and ofs is not None and os_ < ofs - 0.10 \
                and (conv is None or conv < 0.20):
            step -= 0.02
            why.append(f"다른 가게가 더 싸게 팖: 정가의 {os_:.2f} vs 우리 제안 {ofs:.2f}")
        if not why and abs(a) >= 0.01 and offers < 4:
            step = -0.01 if a > 0 else 0.01
            why.append("신호 없음: 0으로 되돌림")
        if step == 0:
            continue
        # a value an operator set outside +-0.06 stays there unless this step moves it back toward the range
        new = round(max(min(ADJ_MIN, a), min(max(ADJ_MAX, a), a + step)), 3)
        if new != a:
            out.append((g, new, " · ".join(why)))
    return out


MATCH_HOURS = 3
MATCH_MIN_SALES = 2                              # a rival needs this many sales of the SKU (in the grade) to count


def rival_match(cfg, now):
    """Per SKU other shops sold in the last MATCH_HOURS: the cheapest credible rival price as a share of list price,
    per grade and overall ("*", grades A and B only: C is clearance). A rival counts for a SKU (and grade) once it sold
    it MATCH_MIN_SALES times; its price is the median of those sales. The shop's pricing library caps our multiplier
    for that SKU at this value minus price.match_gap, never below its floor (price.match_min_margin x cost + fees).
    11-25: SUNGJINHO sold the same eggs, tofu, bean sprouts and milk at .67-.70 while we asked .80+, and took the lead."""
    db = market_db.connect(cfg)
    try:
        cat = market_db.catalog(cfg, db)
        names = {}
        for r in db.execute("select data from ledger where kind='join'"):
            d = json.loads(r["data"] or "null") or {}
            if d.get("role") == "shop" and d.get("url"):
                names[S.norm_url(d["url"])] = d.get("name")
        mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
        by = defaultdict(lambda: defaultdict(list))            # (sku, grade) -> shop -> [ratio]
        for r in db.execute("select data from ledger where kind='settle' and round>=4 and ts>=?", (now - MATCH_HOURS * 3600,)):
            d = json.loads(r["data"] or "null") or {}
            if S.norm_url(d.get("shop")) in mine:
                continue
            sku = d.get("sku") or d.get("item")
            lp = (cat.get(sku) or (None, None, 0))[2] or 0
            if not lp or not d.get("amount"):
                continue
            shop = names.get(S.norm_url(d.get("shop"))) or S.norm_url(d.get("shop"))
            ratio = int(d["amount"]) / lp
            g = d.get("grade") or "?"
            by[(sku, g)][shop].append(ratio)
            if g in ("A", "B"):
                by[(sku, "*")][shop].append(ratio)
    finally:
        db.close()
    med = lambda xs: sorted(xs)[len(xs) // 2]
    out = {}
    for (sku, g), shops in by.items():
        total = sum(len(v) for v in shops.values())
        # the sellers customers actually buy this from: 25%+ of the rival units (a shop that clears two at .58 does not
        # set the market; SUNGJINHO selling 30 at .67 does)
        cands = [(round(med(v), 3), s, len(v)) for s, v in shops.items()
                 if len(v) >= MATCH_MIN_SALES and len(v) >= 0.25 * total]
        if not cands:
            continue
        r, s, n = min(cands)
        out.setdefault(sku, {})[g] = r
        if g == "*":
            out[sku]["n"] = sum(len(v) for v in shops.values())
            out[sku]["by"] = s
    out = {k: v for k, v in out.items() if "*" in v or any(x in v for x in ("A", "B", "C"))}
    top = dict(sorted(out.items(), key=lambda kv: -(kv[1].get("n") or 0))[:40])
    return match_a(cfg, now, top)


MATCH_A_HOURS, MATCH_A_MIN, MATCH_A_PREMIUM = 24, 5, 0.12


def match_a(cfg, now, rows):
    """Grade A follows the market's middle A price, not the cheapest seller (owner 12-01 'A급만 매입하는 방법').
    A is a quarter of the wholesale draws and costs .55-.75 of list (B .40-.60); customers pay for it: over 24 h other
    shops sold A at .69-.79 of list against B at .56-.62 on our staples, and our A units sold within the hour. The
    cheapest-seller rule (or, with no A row, the A/B '*' price) capped our A at cost x 1.15 (~.67) and made the restock
    margin gate refuse nearly every A draw (새청무: no A sold for 7.5 h). Per SKU already matched: A = the median of all
    rival A sales in MATCH_A_HOURS (MATCH_A_MIN+ sales), else the B (or '*') match + MATCH_A_PREMIUM. The pricing
    library still takes the lower of this and its own A level, and never goes under the floor.
    price.match_a = "cheapest" in params.json turns this off."""
    params = S.read_json(PARAMS, {}) or {}
    if ((params.get("price") or {}).get("match_a") or "median") != "median":
        return rows
    db = market_db.connect(cfg)
    try:
        cat = market_db.catalog(cfg, db)
        mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
        pool = defaultdict(list)
        for r in db.execute("select data from ledger where kind='settle' and round>=4 and ts>=?", (now - MATCH_A_HOURS * 3600,)):
            d = json.loads(r["data"] or "null") or {}
            if S.norm_url(d.get("shop")) in mine or d.get("grade") != "A" or not d.get("amount"):
                continue
            sku = d.get("sku") or d.get("item")
            lp = (cat.get(sku) or (None, None, 0))[2] or 0
            if lp:
                pool[sku].append(int(d["amount"]) / lp)
    finally:
        db.close()
    for sku, row in rows.items():
        v = sorted(pool.get(sku) or [])
        base = row.get("B") if isinstance(row.get("B"), (int, float)) else row.get("*")
        if len(v) >= MATCH_A_MIN:
            a, why = v[len(v) // 2], f"market median A, {MATCH_A_HOURS} h, n {len(v)}"
        elif isinstance(base, (int, float)):
            a, why = base + MATCH_A_PREMIUM, f"B match + {MATCH_A_PREMIUM}"
        else:
            continue
        if isinstance(base, (int, float)):
            a = max(a, base)                       # A is never matched under B
        if isinstance(row.get("A"), (int, float)) and row["A"] >= a:
            continue                               # the cheapest credible A seller already asks more: keep it
        row["A"], row["A_by"] = round(min(1.0, a), 3), why
    return rows


def cheap_side(cfg, now, rows):
    """owner 12-01 19:45 "이제 조금 싼 편으로 팔고 ... 3% 정도": every price we match sits price.cheap.off (0.03) under
    the number the rule gives (cheapest credible seller for B and '*', market median for A, or an owner number). Applied
    to the freshly computed table each round, so it does not compound. Food and small goods only: a non-food SKU listed
    at price.cheap.max_list (30,000) or more keeps its number (fridge, mattress, dryer: they sell out at today's price and
    carry ~60% of the profit). The pricing library keeps every price on its floor (cost x match_min_margin + fees), so a
    price already on the floor does not move. The base levels for SKUs without a row were lowered by the same 3% in
    params (price.fresh, price.long_life; price.cheap.base_before holds the old ones).
    Baseline 12-01 (24 h): our price / the market's median for the same SKU and grade 1.033 at the middle (997 offers),
    36% of the offers on the floor; 72 h purchase rate 23.3% at the market price, 24.5% at 3-10% under it."""
    params = S.read_json(PARAMS, {}) or {}
    ch = (params.get("price") or {}).get("cheap") or {}
    try:
        off = float(ch.get("off") or 0)
        max_list = float(ch.get("max_list") or 30000)
    except (TypeError, ValueError):
        return rows
    if not 0 < off <= 0.2:
        return rows
    db = market_db.connect(cfg)
    try:
        cat = market_db.catalog(cfg, db)
        kind = {r["sku"]: r["kind"] for r in db.execute("select sku, kind from catalog")}
    finally:
        db.close()
    for sku, row in rows.items():
        lp = (cat.get(sku) or (None, None, 0))[2] or 0
        if kind.get(sku) != "food" and lp >= max_list:
            continue
        for k in ("A", "B", "*"):
            if isinstance(row.get(k), (int, float)) and not isinstance(row.get(k), bool):
                row[k] = round(row[k] * (1 - off), 3)
        row["cheap_off"] = off
    return rows


MARKET_MIN, MARKET_MIN_UP, MARKET_MIN_LEAF = 5, 10, 30


def board_top(cfg, db, now, tb):
    """(shop URLs, names) of the board's top tb.n student shops by mean rank over tb.hours (logs/board.jsonl; ours left
    out; a shop needs half of the snapshots). Empty when tb.on is false or the board log is too thin.
    owner 12-06 02:30 "여기서 kiro는 빼자. 거기는 가구만 팔잖아": a shop is a price reference for food only when it sells
    food - names in tb.exclude and shops with under tb.min_food24 (10) food sales in 24 h are passed over and the next
    shop on the board takes the place."""
    if not tb.get("on"):
        return set(), []
    n, hours = int(tb.get("n", 6)), float(tb.get("hours", 24))
    skip, min_food = set(tb.get("exclude") or []), int(tb.get("min_food24", 10))
    rk, snaps = defaultdict(list), 0
    try:
        with open(cfg["dir"] / "logs" / "board.jsonl", encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if float(r.get("ts") or 0) < now - hours * 3600:
                    continue
                snaps += 1
                for x in r.get("shops") or []:
                    if isinstance(x.get("rank"), int) and x.get("student") and x.get("name") != cfg["name"]:
                        rk[x["name"]].append(x["rank"])
    except OSError:
        return set(), []
    if snaps < 6:
        return set(), []
    by_name = defaultdict(set)
    for r in db.execute("select data from ledger where kind='join'"):
        d = json.loads(r["data"] or "null") or {}
        if d.get("role") == "shop" and d.get("url") and d.get("name"):
            by_name[d["name"]].add(S.norm_url(d["url"]))
    food = {r["sku"] for r in db.execute("select sku from catalog where kind='food'")}
    sold = Counter()
    for r in db.execute("select data from ledger where kind='settle' and round>=4 and ts>=?", (now - 86400,)):
        d = json.loads(r["data"] or "null") or {}
        if (d.get("sku") or d.get("item")) in food:
            sold[S.norm_url(d.get("shop"))] += 1
    names = []
    for k, _ in sorted(((k, sum(v) / len(v)) for k, v in rk.items() if len(v) >= snaps / 2), key=lambda kv: kv[1]):
        if k in skip or sum(sold[u] for u in by_name.get(k, ())) < min_food:
            continue
        names.append(k)
        if len(names) >= n:
            break
    return {u for k in names for u in by_name.get(k, ())}, names


def market_side(cfg, now, rows):
    """owner 12-02 11:35 "시장가격을 분석해서 그거보다 조금 더 싼 정도로 팔아줘". The market price of a SKU in a grade is the
    median of what OTHER shops sold it for in that grade over 24 h (MARKET_MIN+ sales; else 72 h); our match for that
    grade becomes that x (1 - price.market.under). Measured the same hour on 12 h of our A/B offers: the "3% cheaper"
    rule of 12-01 had us 3.2% ABOVE the market's median at the middle, 72% of comparable offers over it. Two causes:
    (1) the match table only held SKUs rivals sold in the last 3 h plus owner rows of 11-27/28, so everything else sat on
    the base levels (.74-.93 of list: 커피 B .858 vs the market's .589, 다담 된장 .871 vs .693, 현미 B .991 vs .618) and
    did not sell; (2) units bought dear sat on the floor (cost x 1.15) above the market (Kleenex A, 새청무 A, 취나물).
    So: a row for every SKU we hold that the market sells, and the floor for matched SKUs goes to cost x 1.05 (params
    price.match_min_margin). The cheapest-credible-seller number is replaced where the market has a median: it put 새청무
    B at .503 against a median of .550, 8.5% under, and the restock margin gate (which reads this table) then refused
    every B draw costing over .46 of list. A number moves UP to the line only on MARKET_MIN_UP+ sales in 24 h and only
    while price.market.raise is true; down on any median. Non-food listed at price.market.max_list or more is left out
    (fridge, mattress, dryer: we are the only seller). Rows keep "mkt": {grade: [median, sales, hours]}."""
    params = S.read_json(PARAMS, {}) or {}
    mk = (params.get("price") or {}).get("market") or {}
    if not mk.get("on"):
        return rows
    under, max_list, raise_ok = float(mk.get("under", 0.03)), float(mk.get("max_list", 30000)), bool(mk.get("raise", True))
    # owner 12-02 14:50 "쌀 가격을 조금 낮추자. 가구에서 이득을 많이 보니까": price.market.under_sku holds a deeper step for
    # single SKUs (the rice lines 0.06); every other SKU keeps price.market.under.
    usku = {k: float(v) for k, v in (mk.get("under_sku") or {}).items() if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 0.5}
    # owner 12-05 ~22:25 "응 그렇게 진행해줘 사람들이 우리 가게에 많이 오니까 괜찮을것 같고": price.market.under_grade_food holds the
    # step per grade for food ({"B": -0.05, "A": 0.0} = B 5% OVER the market's median, A on it). The three shops that
    # hold the board's top 3 sell at 1.01-1.17 x the median (SUNGJINHO B eggs .651 of list, 80 sold in 48 h, ours .547,
    # 56 sold); our B staple quotes 3-8% over the item's median were bought 28% of the time against 26% around it.
    # A single-SKU row in under_sku still wins; non-food keeps price.market.under.
    ugf = {k: float(v) for k, v in (mk.get("under_grade_food") or {}).items()
           if k in ("A", "B") and isinstance(v, (int, float)) and not isinstance(v, bool) and -0.3 <= v < 0.5}
    db = market_db.connect(cfg)
    try:
        cat = market_db.catalog(cfg, db)
        kind = {r["sku"]: r["kind"] for r in db.execute("select sku, kind from catalog")}
        mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
        d1, d3 = defaultdict(list), defaultdict(list)
        leaf3, all3 = defaultdict(list), defaultdict(list)          # (category, grade) and grade: every rival sale, 72 h
        bys, vol = defaultdict(lambda: defaultdict(list)), Counter()   # 24 h per (sku, grade) per rival shop; rival food deals
        bys3 = defaultdict(lambda: defaultdict(list))               # the same over 72 h
        tb_urls, tb_names = board_top(cfg, db, now, mk.get("top_board") or {})
        for r in db.execute("select ts, data from ledger where kind='settle' and round>=4 and ts>=?", (now - 72 * 3600,)):
            d = json.loads(r["data"] or "null") or {}
            g = d.get("grade")
            if g not in ("A", "B") or not d.get("amount") or S.norm_url(d.get("shop")) in mine or market_db.is_probe(d.get("buyer")):
                continue
            sku = d.get("sku") or d.get("item")
            lp = (cat.get(sku) or (None, None, 0))[2] or 0
            if not lp or (kind.get(sku) != "food" and lp >= max_list):
                continue
            d3[(sku, g)].append(int(d["amount"]) / lp)
            bys3[(sku, g)][S.norm_url(d.get("shop"))].append(int(d["amount"]) / lp)
            leaf3[((cat.get(sku) or (None, None))[1], g)].append(int(d["amount"]) / lp)
            all3[g].append(int(d["amount"]) / lp)
            if r["ts"] >= now - 24 * 3600:
                d1[(sku, g)].append(int(d["amount"]) / lp)
                sh = S.norm_url(d.get("shop"))
                bys[(sku, g)][sh].append(int(d["amount"]) / lp)
                if kind.get(sku) == "food":
                    vol[sh] += 1
    finally:
        db.close()
    inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    held = {u.get("sku") for u in inv}
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)

    def step(sku, g):
        if sku in usku:
            return usku[sku]
        if kind.get(sku) == "food" and g in ugf:
            return ugf[g]
        return under
    touched = set()
    # owner 12-03 14:40 "평균을 보면 안되 상위 상점들을 봐야지. 싸게사는사람보다 싸게 파는거야": the reference is the cheapest
    # of the top food shops (price.market.top_shops by 24 h food deals) that sold the SKU in the grade top_min+ times in
    # 24 h, not the market's median (which mixes in shops few customers use); the median stays the fallback
    # 12-03 16:40 owner "가격은 제일 싼 가게보다 아주 조금 더 싸게야": top_shops "all" = every rival shop with top_min+ sales
    top = set(vol) | {sh for k in bys for sh in bys[k]} if mk.get("top_shops") == "all" else \
        {sh for sh, _ in vol.most_common(int(mk.get("top_shops", 0) or 0))}
    tmin = int(mk.get("top_min", 3))
    for (sku, g), v3 in d3.items():
        if sku not in rows and sku not in held:
            continue
        v1 = d1.get((sku, g)) or []
        v, hrs = (sorted(v1), 24) if len(v1) >= MARKET_MIN else (sorted(v3), 72)
        if len(v) < MARKET_MIN:
            continue
        med = v[len(v) // 2]
        tops = sorted(sorted(x)[len(x) // 2] for sh, x in (bys.get((sku, g)) or {}).items() if sh in top and len(x) >= tmin)
        src = hrs
        if tops:
            med, src = tops[0], "top"
        st_ = step(sku, g)
        # owner 12-06 ~02:00 "가격 책정은 평균으로 보지마 상위 6명만을 봐": price.market.top_board {on, n 6, hours 24}. The
        # reference is the median of what the board's top n student shops (mean rank over `hours`, ours left out) sold the
        # SKU for in the grade: 24 h when they sold it MARKET_MIN+ times, else 72 h; with fewer the market's median
        # above stays. Our price is that x (1 - top_board.step[grade], default 0 = at their level; the +5% for B was
        # set against the whole market's median, which the top shops already sell above). A single-SKU row in
        # under_sku still wins.
        if tb_urls:
            t1 = sorted(x for sh, xs in (bys.get((sku, g)) or {}).items() if sh in tb_urls for x in xs)
            t3 = sorted(x for sh, xs in (bys3.get((sku, g)) or {}).items() if sh in tb_urls for x in xs)
            tv, th = (t1, 24) if len(t1) >= MARKET_MIN else (t3, 72)
            if len(tv) >= MARKET_MIN:
                med, src, v, hrs = tv[len(tv) // 2], "top%d" % len(tb_names), tv, th
                if sku not in usku:
                    st_ = float(((mk.get("top_board") or {}).get("step") or {}).get(g, 0.0))
        tgt = round(med * (1 - st_), 3)
        row = rows.get(sku)
        cur = None if row is None else row.get(g) if num(row.get(g)) else row.get("*") if num(row.get("*")) else None
        if cur is not None and tgt > cur and not (raise_ok and hrs == 24 and len(v) >= MARKET_MIN_UP):
            continue
        row = rows.setdefault(sku, {"n": 0, "by": "market median"})
        row[g] = tgt
        row.setdefault("mkt", {})[g] = [round(med, 3), len(v), src]
        touched.add(sku)
    # 12-02 11:45: 69 of our 81 fresh units were SKUs the market sold fewer than 5 times in the grade (held 40-60 h at .65
    # of list at the middle, grains B at .79 against the market's .59 for grains, coffee/tea A at .91 against .75). With no
    # median of their own they take the market's level for the grade in their category (MARKET_MIN_LEAF+ rival sales in
    # 72 h), else in all food and small goods, x (1 - under). A cap only: it never lifts a price.
    for u in inv:
        sku, g = u.get("sku"), str(u.get("grade") or "")[:1]
        lp = int(u.get("list_price") or 0)
        if g not in ("A", "B") or not lp or (kind.get(sku) != "food" and lp >= max_list) or g in ((rows.get(sku) or {}).get("mkt") or {}):
            continue
        lf = (cat.get(sku) or (None, None))[1]
        ref, src = (sorted(leaf3[(lf, g)]), "category") if len(leaf3.get((lf, g)) or []) >= MARKET_MIN_LEAF else (sorted(all3[g]), "all")
        if len(ref) < MARKET_MIN_LEAF:
            continue
        med = ref[len(ref) // 2]
        tgt = round(med * (1 - step(sku, g)), 3)
        row = rows.get(sku)
        cur = None if row is None else row.get(g) if num(row.get(g)) else row.get("*") if num(row.get("*")) else None
        if cur is not None and tgt >= cur:
            continue
        row = rows.setdefault(sku, {"n": 0, "by": "market level"})
        row[g] = tgt
        row.setdefault("mkt", {})[g] = [round(med, 3), len(ref), src]
        touched.add(sku)
    for sku in touched:
        row = rows[sku]
        if num(row.get("B")):
            row["*"] = row["B"]                    # units whose grade has no row of its own take the B price
        if num(row.get("A")) and num(row.get("B")) and row["A"] < row["B"]:
            row["A"] = row["B"]                    # A is never matched under B
        row["under"] = step(sku, "B")
    return rows


def c_side(cfg, now, params):
    """owner 12-05 ~23:00 "3번은 기간이 긴거부터 수행해줘. 어느 기간부터 안팔리는 C는 그냥 폐기 시키는 방향으로 가줘": grade C
    food with params.clear.c_market.min_left_h (48) or more hours left is offered as a normal line at what the market
    pays for grade C; C under that waits for disposal. Market-wide 96 h (676 C food sales): 24 h+ left sold at .45-.50 of
    list, 12-24 h .35, 6-12 h .32; food that keeps a month sold as C with 191 h left at the middle (3% under 48 h).
    The reference is the SKU's own C median when other shops sold it MIN+ times as C in c_market.hours (sales with
    min_left_h+ left only), else the median of its shelf-life class (kept a week or less / longer), for every food SKU
    we hold in grade C that keeps more than min_left_h.
    Two paths of the agent's price tool carry it (tools/a2a_price _cprice; no tool is changed):
      sell  -> params.clear.c_sell_sku {sku: share of list, "min_left_h"}: the unit is a normal offer at
               max(list x share, cost x 1.1 + fee). Used when that cost floor is within 5% of the market price.
      ratio -> where the floor is above the market's C price (49 of 70 units on 12-05: bought as B at .52-.60 of list,
               the market pays .48 for C) the SKU is listed in c_sell_sku with share 0: the handler still keeps the unit
               as an offer (it checks the SKU and the hours left), the price tool finds no valid share and prices it by
               clear.c_any_ratio_sku = market price / our middle unit cost (cost x ratio, no floor). Under cost, but an
               expired unit returns nothing.
    Returns {"sell": map, "ratio": map} or None (leave the stored maps alone)."""
    cm = (params.get("clear") or {}).get("c_market") or {}
    if not cm.get("on"):
        return None
    mh, hours, mn = float(cm.get("min_left_h", 48)), float(cm.get("hours", 96)), int(cm.get("min_n", 5))
    inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
    db = market_db.connect(cfg)
    try:
        cat = market_db.catalog(cfg, db)
        by, cls = defaultdict(list), defaultdict(list)
        for r in db.execute("select ts, data from ledger where kind='settle' and round>=4 and ts>=?", (now - hours * 3600,)):
            d = json.loads(r["data"] or "null") or {}
            sku = d.get("sku") or d.get("item")
            v = cat.get(sku) or (None,) * 5
            if d.get("grade") != "C" or not d.get("amount") or not v[2] or v[3] != "food" or not v[4] or not d.get("expires_at") \
                    or S.norm_url(d.get("shop")) in mine or market_db.is_probe(d.get("buyer")):
                continue
            if (float(d["expires_at"]) - r["ts"]) / 3600.0 < mh:          # clearance sales of nearly dead units are no price
                continue
            by[sku].append(int(d["amount"]) / v[2])
            cls["week" if v[4] <= 168 else "long"].append(int(d["amount"]) / v[2])
    finally:
        db.close()
    med = lambda x: sorted(x)[len(x) // 2]
    costs = defaultdict(list)
    for u in inv:
        sku = u.get("sku")
        v = cat.get(sku) or (None,) * 5
        if str(u.get("grade") or "")[:1] != "C" or v[3] != "food" or not v[4] or v[4] <= mh or not u.get("expires_at") \
                or (float(u["expires_at"]) - now) / 3600.0 < mh or not u.get("cost"):
            continue
        costs[sku].append(float(u["cost"]))
    # Both paths price per SKU while our units of one SKU cost differently (a lot's cost is shared by its units).
    # Share path (every unit at the market price or its own cost floor) when the floor of at least half of the units
    # is within 5% of the market price: 15 of 21 tea units on 12-05, the dearer 6 stay at their floor. Else the ratio
    # path, r tried at market / each unit's cost and kept where the units priced within 5% of the market bring most.
    sell, ratio = {}, {}
    for sku, cs in costs.items():
        v = cat[sku]
        kls = cls.get("week" if v[4] <= 168 else "long") or []
        ref = by.get(sku) if len(by.get(sku) or []) >= mn else kls
        if not ref or len(ref) < mn:
            continue
        share = med(ref)
        if len(kls) >= mn:                              # one shop dumping a SKU (rice 5kg C at .277 on 12-05) is no price
            share = max(share, 0.85 * med(kls))
        share = round(min(1.0, max(0.2, share)), 3)
        tgt = v[2] * share
        if 2 * sum(1 for c_ in cs if (c_ * 1.1 + 210) / 0.99 <= tgt * 1.05) >= len(cs):
            sell[sku] = share
            continue
        best = (0.0, None)
        for c0 in sorted(set(cs)):
            r_ = round(min(1.5, max(0.3, tgt / c0)), 2)
            got = sum(c_ * r_ for c_ in cs if c_ * r_ <= tgt * 1.05)
            if got > best[0]:
                best = (got, r_)
        if best[1] is not None:
            sell[sku] = 0
            ratio[sku] = best[1]
    sell["min_left_h"] = mh
    return {"sell": sell, "ratio": ratio}


def c_out(cfg, now, params):
    """owner 12-08 15:40 "잡화 C도 원가 아래로 팔아버려 그리고 마감 뒤까지 기한이 남는 얘들도 헐값에 팔아버려. C를 없애는걸
    최우선으로 해. 손해봐도 되고, 무료로 줘도 돼": while params.clear.c_out.on every SKU we hold a grade C unit of (food and
    goods, whatever time is left) goes out at cost x ratio (the price tool's floor is 100 credits), over the market C
    price of c_side. A unit that cost big_cost or more starts at big_ratio and falls to ratio big_after_h after `since`.
    Same two maps as c_side: c_sell_sku {sku: 0} keeps a food unit a normal offer in the handler (min_left_h hours
    left), c_any_ratio_sku {sku: ratio} is the price. Goods have no expiry, so the handler shows them only on a
    clearance word until its own rule changes (agent task). Returns {"ratio": map, "min_left_h": h} or None."""
    co = (params.get("clear") or {}).get("c_out") or {}
    if not co.get("on"):
        return None
    r, big, br = float(co.get("ratio", 0.1)), float(co.get("big_cost", 100000)), float(co.get("big_ratio", 0.3))
    late = now >= float(co.get("since") or 0) + float(co.get("big_after_h", 24)) * 3600
    inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    top = defaultdict(float)
    for u in inv:
        if str(u.get("grade") or "")[:1].upper() == "C" and u.get("sku"):
            top[u["sku"]] = max(top[u["sku"]], float(u.get("cost") or 0))
    # owner 12-10 12:00 "응 올려봐": clear.c_out.sku_ratio {sku: ratio of cost} is the price of that SKU's C units instead
    # of the giveaway ratio (the C fridge at a normal-looking price: 1% of cost and 1 won drew "수상해서 사지 않았어요").
    ov = {k: float(v) for k, v in (co.get("sku_ratio") or {}).items()
          if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < float(v) <= 1.5}
    ratio = {k: (r if late or c < big else br) for k, c in top.items()}
    if co.get("mode") == "market":
        # owner 12-10 12:10 "그럼 그냥 C 급으로써 정상가격으로 바꾸고, 조금씩 팔아봐봐": every held C SKU at what the market
        # pays for grade C instead of the giveaway ratio. Our own record: the SKUs we still hold sold 0 of 208 offers under
        # 5% of list and 7 of 167 at 45-65%; the market sold 962 C food units in 7 days at a median .50 of list, 4 of them
        # under 5%. Reference: the SKU's own C median when the market sold it market_min_n+ times in market_hours, else
        # the median of its class (goods / food kept a week or less / longer), else food_share / goods_share of list.
        try:
            ratio = c_out_market(cfg, now, co, inv, top)
        except Exception as e:  # noqa: BLE001
            print("pricer c_out market", e)
    ratio.update({k: v for k, v in ov.items() if k in top})
    return {"ratio": ratio, "min_left_h": float(co.get("min_left_h", 1))}


def c_out_market(cfg, now, co, inv, top):
    """{sku: ratio of cost} that puts each held grade C SKU at the market's C price (see c_out, mode "market")."""
    hours, mn = float(co.get("market_hours", 168)), int(co.get("market_min_n", 3))
    dflt = {"food": float(co.get("food_share", 0.5)), "goods": float(co.get("goods_share", 0.35))}
    mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
    kls = lambda v: "goods" if v[3] != "food" else "week" if (v[4] or 0) <= 168 else "long"
    db = market_db.connect(cfg)
    try:
        cat = market_db.catalog(cfg, db)
        by, cls = defaultdict(list), defaultdict(list)
        for row in db.execute("select data from ledger where kind='settle' and round>=4 and ts>=?", (now - hours * 3600,)):
            d = json.loads(row["data"] or "null") or {}
            sku = d.get("sku") or d.get("item")
            v = cat.get(sku) or (None,) * 5
            if d.get("grade") != "C" or not d.get("amount") or not v[2] or S.norm_url(d.get("shop")) in mine \
                    or market_db.is_probe(d.get("buyer")):
                continue
            by[sku].append(int(d["amount"]) / v[2])
            cls[kls(v)].append(int(d["amount"]) / v[2])
    finally:
        db.close()
    med = lambda x: sorted(x)[len(x) // 2]
    out = {}
    for sku, cost in top.items():
        v = cat.get(sku) or (None,) * 5
        if not v[2] or cost <= 0:
            continue
        k_ = kls(v)
        ref = by.get(sku) if len(by.get(sku) or []) >= mn else cls.get(k_) or []
        share = med(ref) if len(ref) >= mn else dflt["goods" if k_ == "goods" else "food"]
        share = min(1.0, max(0.2, share))
        out[sku] = round(min(1.5, max(0.05, v[2] * share / cost)), 3)
    return out


def market_avg(cfg, now, hours=3, min_n=5):
    """Per SKU, the average price (won) of every settled sale in the market in the last `hours` (all shops, from the
    public ledger), for SKUs with min_n+ sales: the handler tells a customer when our offer is under it (user 11-25 21:00:
    show we are cheaper without naming any shop; anyone can check the ledger)."""
    db = market_db.connect(cfg)
    try:
        acc = defaultdict(list)
        for r in db.execute("select data from ledger where kind='settle' and round>=4 and ts>=?", (now - hours * 3600,)):
            d = json.loads(r["data"] or "null") or {}
            if d.get("amount"):
                acc[d.get("sku") or d.get("item")].append(int(d["amount"]))
    finally:
        db.close()
    return {s: {"avg": int(round(sum(v) / len(v), -1)), "n": len(v)} for s, v in acc.items() if len(v) >= min_n}


def arm_result(cfg, since):
    """Per arm since `since`: offers, gain from the offers that sold (amount - fee - cost), gain per offer."""
    offers = [o for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl")
              if not market_db.is_probe(o.get("who")) and o.get("t", 0) >= since and o.get("arm") in (0, 1, "0", "1")]
    db = market_db.connect(cfg)
    try:
        sold = {}
        for r in db.execute("select data from ledger where kind='settle' and ts>=?", (since,)):
            d = json.loads(r["data"] or "null") or {}
            if d.get("unit"):
                sold[d["unit"]] = (int(d.get("amount") or 0), int(d.get("shop_fee") or 0))
    finally:
        db.close()
    res = defaultdict(lambda: {"offers": 0, "sold": 0, "gain": 0})
    counted = set()
    for o in offers:
        a = res[int(o["arm"])]
        a["offers"] += 1
        u = o.get("unit")
        if u in sold and u not in counted:
            counted.add(u)
            amt, fee = sold[u]
            a["sold"] += 1
            a["gain"] += amt - fee - int(o.get("cost") or 0)
    for a in res.values():
        a["gain_per_offer"] = round(a["gain"] / a["offers"]) if a["offers"] else None
    return dict(res)


def level_move(arms, gap):
    """+/-LEVEL_STEP or 0, and why."""
    a0, a1 = arms.get(0) or {}, arms.get(1) or {}
    if (a0.get("offers") or 0) < LEVEL_MIN_OFFERS or (a1.get("offers") or 0) < LEVEL_MIN_OFFERS:
        return 0.0, f"표본 부족 (기준 {a0.get('offers', 0)}건, {gap:.2f} 싸게 {a1.get('offers', 0)}건, 각 {LEVEL_MIN_OFFERS}건 필요)"
    g0, g1 = a0["gain_per_offer"] or 0, a1["gain_per_offer"] or 0
    if g1 > g0 * 1.15 and g1 > 0:
        return -LEVEL_STEP, f"싼 쪽이 제안당 이익 {g1} > 기준 {g0}: 전체 가격 -{LEVEL_STEP}"
    if g0 > g1 * 1.15 and g0 > 0:
        return LEVEL_STEP, f"기준가가 제안당 이익 {g0} > 싼 쪽 {g1}: 전체 가격 +{LEVEL_STEP}"
    return 0.0, f"차이 작음 (기준 {g0}, 싼 쪽 {g1})"


def run(cfg, dry=False):
    import brain                                       # BOUNDS: the ranges every role keeps to
    now = time.time()
    st = S.read_json(cfg["state_dir"] / "pricer.json", {}) or {}
    params = json.loads(PARAMS.read_text(encoding="utf-8"))
    price = params.setdefault("price", {})
    adj = price.setdefault("adj", {})
    view = market_db.price_view(cfg, hours=3)
    changes = []
    last = st.get("group_changed", {})
    for g, new, why in group_moves(view["by_leaf"], adj, last, now):
        changes.append({"path": f"price.adj.{g}", "old": adj.get(g, 0.0), "new": new, "why": why})
        adj[g] = new
        last[g] = now
    if price.get("match_on", True):
        new_match = rival_match(cfg, now)
        # user 11-26 (option 2): sell a little above the cheapest rival; price.match_over is added to every rival price
        # we match (the handler caps at match - match_gap, so 0.04 over and 0.01 gap = 3 points above the rival)
        over = float(price.get("match_over") or 0)
        if over:
            for row in new_match.values():
                for k in ("A", "B", "C", "*"):
                    if isinstance(row.get(k), (int, float)):
                        row[k] = round(min(1.0, row[k] + over), 3)
                row["over"] = over
        # 11-27 (user: "계란 가격 맞추기"): the owner's match targets (price.match_owner) override the rival-derived ones
        for s_, row_ in (price.get("match_owner") or {}).items():
            if isinstance(row_, dict):
                new_match[s_] = dict(row_)
        new_match = cheap_side(cfg, now, new_match)      # owner 12-01: a little under the market, owner rows included
        new_match = market_side(cfg, now, new_match)     # owner 12-02: the market's median per SKU and grade, a little under it
        old_match = price.get("match") or {}
        moved = [s for s in set(new_match) | set(old_match)
                 if abs(float((new_match.get(s) or {}).get("*") or 0) - float((old_match.get(s) or {}).get("*") or 0)) >= 0.02
                 or set(k for k in (new_match.get(s) or {}) if k in "ABC") != set(k for k in (old_match.get(s) or {}) if k in "ABC")
                 or abs(float((new_match.get(s) or {}).get("A") or 0) - float((old_match.get(s) or {}).get("A") or 0)) >= 0.02
                 or abs(float((new_match.get(s) or {}).get("B") or 0) - float((old_match.get(s) or {}).get("B") or 0)) >= 0.02]
        if moved:
            price["match"] = new_match
            price.setdefault("match_gap", 0.01)
            price.setdefault("match_min_margin", 1.10)
            changes.append({"path": "price.match", "old": len(old_match), "new": len(new_match),
                            "why": f"rival prices (cheapest credible seller, 3 h): {len(new_match)} SKUs, {len(moved)} moved; "
                                   + ", ".join(f"{s} {new_match[s].get('*')}" for s in list(new_match)[:6] if new_match[s].get('*'))})
    try:                                               # owner 12-05: grade C with time left at the market's C price
        cm_ = c_side(cfg, now, params)
        if cm_ is not None:
            cl_ = params.setdefault("clear", {})
            old_c, old_r = cl_.get("c_sell_sku") or {}, cl_.get("c_any_ratio_sku") or {}
            base_r = cl_.setdefault("c_any_ratio_sku_owner", dict(old_r))   # the owner's 12-03 clearance list, kept as it was
            new_c, new_r = cm_["sell"], dict(old_r)    # rows other code adds (ops/clear_ladder.py) stay
            for k in cl_.get("c_market_ratio_skus") or []:   # rows this rule set before and no longer needs: as they were
                if k not in cm_["ratio"]:
                    new_r.pop(k, None)
                    if k in base_r:
                        new_r[k] = base_r[k]
            new_r.update(cm_["ratio"])
            cl_["c_market_ratio_skus"] = sorted(cm_["ratio"])
            co_ = c_out(cfg, now, params) or {"ratio": {}}          # owner 12-08: every held C SKU at a giveaway price
            for k in cl_.get("c_out_skus") or []:                   # no C unit of it left: back to the rows above
                if k not in co_["ratio"] and k not in cm_["ratio"]:
                    new_r.pop(k, None)
                    if k in base_r:
                        new_r[k] = base_r[k]
            for k, v in co_["ratio"].items():
                new_c[k], new_r[k] = 0, v
            if co_["ratio"]:
                new_c["min_left_h"] = co_["min_left_h"]
            cl_["c_out_skus"] = sorted(co_["ratio"])
            far = lambda a_, b_: set(a_) != set(b_) or any(abs(float(a_[k]) - float(b_.get(k) or 0)) >= 0.02 for k in a_)
            if far(new_c, old_c) or far(new_r, old_r):
                cl_["c_sell_sku"], cl_["c_any_ratio_sku"] = new_c, new_r
                n_mkt = sum(1 for k, v in new_c.items() if k != "min_left_h" and v)
                changes.append({"path": "clear.c_sell_sku", "old": len(old_c), "new": new_c,
                                "why": f"grade C food with {new_c.get('min_left_h'):g} h+ left is a normal offer at the market's "
                                       f"C price: {n_mkt} SKUs by share of list, {len(cm_['ratio'])} SKUs by cost ratio "
                                       f"(their cost x 1.1 floor is over the market price)"})
                changes.append({"path": "clear.c_any_ratio_sku", "old": len(old_r), "new": new_r,
                                "why": (f"owner 12-08 C out: {len(co_['ratio'])} held C SKUs at cost x ratio (clear.c_out); "
                                        if co_["ratio"] else "")
                                       + "market C price / our middle unit cost for the SKUs priced by cost ratio; the other "
                                       "rows are clear.c_any_ratio_sku_owner (owner 12-03 clearance) unchanged"})
    except Exception as e:  # noqa: BLE001
        print("pricer c_side", e)
    avg = market_avg(cfg, now)
    old_avg = price.get("market_avg") or {}
    if set(avg) != set(old_avg) or any(abs(avg[k]["avg"] - (old_avg.get(k) or {}).get("avg", 0)) >= 100 for k in avg):
        price["market_avg"] = avg
        changes.append({"path": "price.market_avg", "old": len(old_avg), "new": len(avg),
                        "why": "3 h market average sale price per SKU (5+ sales): " + ", ".join(f"{k} {v['avg']}" for k, v in list(avg.items())[:5])})
    level_since = st.get("level_since") or (now - 6 * 3600)
    arms = arm_result(cfg, level_since)
    step, level_why = level_move(arms, float(price.get("arm_gap", 0.08)))
    if False and step and now - st.get("level_changed", 0) >= LEVEL_GAP:   # 11-25 20:00: off (arm gains were noise; price.match sets contested prices)
        for k in LEVEL_KEYS:
            node, key = price, k.split(".")
            for part in key[:-1]:
                node = node.setdefault(part, {})
            old = node.get(key[-1])
            if not isinstance(old, (int, float)):
                continue
            lo, hi = brain.BOUNDS.get("price." + k, (0.4, 1.0))
            base = (st.setdefault("level_base", {})).setdefault(k, old)          # where this era started
            lo, hi = max(lo, base - LEVEL_DRIFT), min(hi, base + LEVEL_DRIFT)
            new = round(max(lo, min(hi, old + step)), 3)
            if new != old:
                node[key[-1]] = new
                changes.append({"path": "price." + k, "old": old, "new": new, "why": level_why})
        st["level_changed"] = now
        st["level_since"] = now                        # a new level starts a new comparison
    st.update(at=int(now), group_changed=last, adj=adj, level=level_why, arms={str(k): v for k, v in arms.items()},
              view={g: view["by_leaf"][g] for g in list(view["by_leaf"])[:14]}, trend=view["trend"],
              last_changes=(changes + list(st.get("last_changes") or []))[:20])
    if changes and not dry:
        params["version"] = int(params.get("version") or 0) + 1
        params["updated"] = S.now_kst().isoformat(timespec="seconds")
        params["updated_by"] = "pricer"
        tmp = PARAMS.with_name(".params.json.tmp")
        tmp.write_text(json.dumps(params, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(PARAMS)
        with open(cfg["dir"] / "logs" / "params.jsonl", "a", encoding="utf-8") as f:
            for c in changes:
                f.write(json.dumps(dict(c, role="pricer", ts=int(now)), ensure_ascii=False) + "\n")
    if not dry:
        S.write_json_atomic(cfg["state_dir"] / "pricer.json", st)
    return {"changes": changes, "level": level_why, "arms": arms}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cfg = S.config()
    market_db.update(cfg)
    print(json.dumps(run(cfg, a.dry_run), ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
