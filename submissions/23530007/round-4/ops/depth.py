#!/usr/bin/env python3
"""Hold more of the market's best sellers than any rival (user 11-25 20:35: apply now).

    .venv/bin/python ops/depth.py          print the targets it would set (no write)

Why (11-25, last 10 h, the 6 best-selling SKUs, 10-minute snapshots of /api/shops): when SUNGJINHO held more units of
a SKU than we did, we made 41% of that SKU's sales between us (330 sales); when we held more, 62% (34 sales). Customers
see every shop's stock per SKU and go where the item is plentiful. SUNGJINHO keeps 60 SKUs deep in the best sellers;
we kept 111 SKUs thin.

update() runs every 10 minutes (watch.py check_prices): for the TOP SKUs by market sales in 3 h, target = the largest
rival's units x OVER + EXTRA, at least what the market sells in 3 h x 0.4, at most CAP. It writes params.depth
{targets: {sku: units}, at}; the agent's restock buys fast lines up to max(its own need, the target), and the
self-check gives the fast-line budget what it takes to fill the gap (ops/selfcheck.py). Slow SKUs are not bought while
stock is over the ceiling, so the stock's cost moves into the best sellers instead of growing.
"""
import json
import sqlite3
import math
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

PARAMS = OPS / "params.json"
TOP, OVER, EXTRA, CAP = 10, 1.1, 2, 70   # 11-26: 6 -> 10, rice/tofu/mackerel/coffee (7th-10th) went to SUNGJINHO


# 11-26 21:00 KST (user: fresh A/B of the four best sellers first; the shelf was 69% C and the 1 h share fell to 13%):
# for these lines a unit with under HALF its life left, or graded C, no longer counts toward the target (+20 at most;
# 21:30: 35 of 38 eggs and 36 of 49 teas were C and the lines looked full while customers bought B/A elsewhere), so restock
# buys them fresh first inside the window budget; the old ones go out through the clearance rules
TOP_FRESH = {"Gab7c8b3d", "G159be1f8", "G0746760c", "G02f9f99c"}   # eggs, 취나물, 둥굴레차, 총각김치

def targets(ctx):
    me = ctx.me
    sold3 = Counter(ctx.sku(d) for ts, w, d in ctx.settles if ts >= ctx.now - 3 * 3600 and ctx.sku(d))
    out = {}
    sellers = Counter((w, ctx.sku(d)) for ts, w, d in ctx.settles if ts >= ctx.now - 3 * 3600)
    for sku, n in sold3.most_common(TOP):
        # only rivals that actually sell this SKU (2+ in 3 h): choo-chu holds ~500 units and sells almost nothing
        rival = max((v.get(sku, 0) for k, v in ctx.shelf_now.items() if k != me and sellers[(k, sku)] >= 2), default=0)
        t = min(CAP, max(math.ceil(rival * OVER) + EXTRA, math.ceil(n * 0.4)))
        # 11-26 (investigator): two flounder SKUs expired for 70k and 63 stir-fried greens sat over target: food that
        # spoils within 24 h is held only to what we sell before it spoils (our 6-hour sales x shelf_hours / 6)
        hrs = (ctx.cat.get(sku) or (None,) * 5)[4]
        # 11-26 22:55 (audit): a unit of food that keeps 24 h or less is hidden by the handler on arrival (a2a_state
        # hides < 24 h left), restock never buys flounder, and these lines lost 103k in 36 h. Not a target until the
        # owner decides (question: flounder A-only trial after #335).
        if hrs and hrs <= 24:
            continue
        # 11-26 07:40 (user: cut spoilage; 24 h expired 342k = 9.5 % of cost sold): lots arrive with part of the life
        # gone, so food that keeps 48 h or less is held to what we sell in HALF its shelf life
        if hrs and hrs <= 48:
            ours6 = sum(1 for ts, w, d in ctx.settles if w == me and ts >= ctx.now - 6 * 3600 and ctx.sku(d) == sku)
            t = min(t, max(2, math.ceil(ours6 * (hrs / 2) / 6)))
        out[sku] = int(t)
    return out


def empty_share(c, now, hours=24):
    """Owner 12-03 14:55 ("매입 창 사이에 재고가 떨어지는건 좋은거야 ... 근데 그게 어느정도인지가 중요해", then "1~3번 바로"):
    the share of the last `hours` each food SKU had no A/B unit on our shelf, rebuilt backwards from the A/B held now,
    our purchases (state/buys.jsonl; every unit bought since 12-01 is A/B) and our A/B sales. Expiry and grade drift
    are not in it, so it is a lower bound of the empty time. Measured 12-03 14:40: 취나물 90%, 둥굴레차 86%, 두부 74%,
    부추 54%, 고등어 50%, 쌈채소 46%, 쌀 44%, 계란 41%."""
    t0 = now - hours * 3600
    inv = ((S.read_json(c.cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    held = Counter(u.get("sku") for u in inv if str(u.get("grade") or "")[:1] in ("A", "B"))
    ev = defaultdict(list)
    try:
        import market_db
        for x in market_db.jsonl(c.cfg["dir"] / "state" / "buys.jsonl")[-20000:]:
            if x.get("took") and (x.get("t") or 0) >= t0 and x.get("sku"):
                ev[x["sku"]].append((x["t"], -int(x.get("qty") or 1)))
    except Exception:  # noqa: BLE001
        return {}
    for ts, w, d in c.settles:
        s = c.sku(d)
        if w == c.me and ts >= t0 and s and str(d.get("grade") or "")[:1] in ("A", "B"):
            ev[s].append((ts, 1))
    out = {}
    for s in set(ev) | set(held):
        h, last, empty = held[s], now, 0.0
        for t, dq in sorted(ev.get(s) or [], reverse=True):
            if h <= 0:
                empty += last - max(t, t0)
            h, last = max(0, h + dq), t            # a unit that left A/B by turning C or expiring is not logged
        if h <= 0:
            empty += last - t0
        out[s] = round(empty / (hours * 3600), 3)
    return out


def window_fit(c, cfg, params, now=None, commit=False, lines=None):
    """Owner 12-03 17:55: "버티면 안돼. 아주 조금 부족해야해" - the fresh (A/B) units a best seller holds at a window's open
    are sized so the shelf runs out a little before the next window, never so it lasts.

    lam = units we sell per window (~20 min) while an A/B unit is on the shelf (own A/B sales / in-stock time over 24 h,
    empty_share; under 5 own sales: the market's 24 h sales x our food share). With n units and Poisson demand the shelf
    is empty for f(n) = E[(1 - T_n)+] of the window (T_n = time of the n-th sale). Measured 12-03: lam 0.90 rice, 0.79
    eggs / chwinamul / tea, 0.15-0.33 the rest - so 1 unit leaves rice empty 34% of a window and 2 units 9% (it lasts).
    params depth.window_fit.empty: the target empty share (0.15); the level alternates between the two n around it by the
    window number (golden-ratio sequence) so the average empty share is the target. Promised SKUs keep >= 1.
    Food with market 24 h sales >= min_mkt24, and (12-04 owner "모든 품목에 대해서", params window_fit.all_lines) every food
    line we stock (lines: the targets before this step, minus the owner's no_buy). Returns {sku: {"n", "lam", "lo", "p"}}."""
    cfgw = ((params.get("depth") or {}).get("window_fit") or {})
    if not cfgw.get("on"):
        return {}
    now = now or time.time()
    import market_db
    target = float(cfgw.get("empty", 0.15))
    emp = empty_share(c, now)
    mk = Counter(c.sku(d) for ts, w, d in c.settles if ts >= now - 86400 and c.sku(d))
    ours = Counter(c.sku(d) for ts, w, d in c.settles if w == c.me and ts >= now - 86400 and c.sku(d)
                   and str(d.get("grade") or "")[:1] in ("A", "B"))
    food = lambda s: (c.cat.get(s) or (None,) * 5)[3] == "food"   # noqa: E731
    share = sum(v for s, v in ours.items() if food(s)) / max(1, sum(v for s, v in mk.items() if food(s)))
    wins = sorted({int(x["win"]) for x in market_db.jsonl(cfg["dir"] / "state" / "buys.jsonl")[-20000:]
                   if str(x.get("win", "")).isdigit() and int(x["win"]) > now - 86400})
    gaps = sorted(b - a for a, b in zip(wins, wins[1:]) if b > a)
    W = gaps[len(gaps) // 2] if gaps else 1200
    k = int(now // W)
    pj = S.read_json(cfg["dir"] / "state" / "promises.json", {}) or {}
    prom = set((pj.get("skus") or {}) if now - float(pj.get("built_at") or 0) < 1800 else {})

    def f(n, lam):                                   # E[(1 - T_n)+], T_n ~ Erlang(n, lam), window = 1
        if n <= 0:
            return 1.0
        out = 1.0
        for j in range(n):                           # integral_0^1 P(N_t = j) dt = P(Gamma(j+1, lam) <= 1) / lam
            cdf = 1.0 - math.exp(-lam) * sum(lam ** i / math.factorial(i) for i in range(j + 1))
            out -= cdf / lam
        return max(0.0, out)

    # 12-03 18:50 owner "빈시간이 5%가 되도록 매입 수를 계속 조절해줘. 남으면 조금 적게 매입하고, 부족하면 조금 더 매입하고":
    # a feedback offset per SKU on top of the Poisson level (state/window_fit_ctl.json). Every ctl.every_min, from the last
    # ctl.hours: shelf empty more than band_hi of the time and it sold -> +step; empty under band_lo while A/B units are
    # still held at that level (left over) -> -step. The level is fractional (base + offset); the window number alternates
    # floor/ceil so the average matches. (Replaces the 18:35 bump.)
    ct = cfgw.get("ctl") or {}
    H_ = float(ct.get("hours", 3))
    emp_r = empty_share(c, now, hours=H_) if ct.get("on") else {}
    ours_r = Counter(c.sku(d) for ts, w, d in c.settles if w == c.me and ts >= now - H_ * 3600
                     and c.sku(d) and str(d.get("grade") or "")[:1] in ("A", "B"))
    inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    fresh = Counter(u.get("sku") for u in inv if str(u.get("grade") or "")[:1] in ("A", "B"))
    cpath = cfg["dir"] / "state" / "window_fit_ctl.json"
    ctl = S.read_json(cpath, {}) or {}
    changed = False
    rows = {}
    lines = set(lines or ()) if cfgw.get("all_lines") else set()
    for s in sorted(set(mk) | lines):
        m = mk.get(s, 0)
        if not food(s) or (m < int(cfgw.get("min_mkt24", 20)) and s not in lines):
            continue
        inst = (1 - emp.get(s, 1.0)) * 86400
        rate = ours[s] / inst if inst > 3600 and ours[s] >= 5 else m * share / 86400
        lam = max(0.01, rate * W)
        lo = 0
        while f(lo + 1, lam) > target and lo < 8:
            lo += 1                                  # f(lo) > target >= f(lo + 1)
        p = (f(lo, lam) - target) / max(1e-9, f(lo, lam) - f(lo + 1, lam))
        base = lo + min(1.0, max(0.0, p))
        st_ = ctl.get(s) or {"off": 0.0, "t": 0}
        off = float(st_.get("off") or 0)
        er = emp_r.get(s)
        why = None
        if ct.get("on") and commit and now - float(st_.get("t") or 0) >= float(ct.get("every_min", 60)) * 60 and er is not None:
            lvl = max(0.0, base + off)
            if er > float(ct.get("band_hi", 0.10)) and ours_r[s] >= 1:
                off, why = off + float(ct.get("step", 0.5)), f"short: empty {er:.0%} of {H_:g} h, sold {ours_r[s]}"
            elif er < float(ct.get("band_lo", 0.02)) and fresh[s] >= max(1, round(lvl)):
                off, why = off - float(ct.get("step", 0.5)), f"left: empty {er:.0%}, {fresh[s]} A/B still held"
            off = min(float(ct.get("max_off", 4)), max(float(ct.get("min_off", -2)), off))
            ctl[s] = {"off": off, "t": int(now), "why": why or f"hold: empty {er:.0%}", "name": str(c.name(s))[:20]}
            changed = True
        x = min(float(ct.get("max_n", 6)), max(0.0, base + off))
        n = int(x) + (1 if (k * 0.6180339887) % 1 < x - int(x) else 0)
        if s in prom:
            n = max(n, 1)
        rows[s] = {"n": n, "x": round(x, 2), "base": round(base, 2), "off": off, "empty_recent": er, "sold_recent": ours_r[s],
                   "lam": round(lam, 3), "lo": lo, "p": round(p, 2), "name": str(c.name(s))[:20]}
    if changed:
        S.write_json_atomic(cpath, ctl)
        try:
            with open(cfg["dir"] / "logs" / "window_fit.jsonl", "a", encoding="utf-8") as f_:
                f_.write(json.dumps({"t": int(now), "rows": {s_: [r_["x"], r_["off"], r_["empty_recent"], r_["sold_recent"]]
                                                               for s_, r_ in rows.items()}}, ensure_ascii=False) + "\n")
        except Exception:  # noqa: BLE001
            pass
    return rows


def flow_targets(c, new, params, now=None):
    """User 11-26 23:10 KST: "재고는 줄이면서 신선한 제품들이 계속 들어오면서 동시에 나가도록 최적의 밸런스" and "재고가
    약간 부족해도 돼". Flow mode (params depth.mode = "flow"): for every SKU in the targets, hold only the FRESH (grade A/B)
    units that sell in the next H hours (H = 2 h for food keeping <= 48 h, 3 h up to 168 h, 4 h longer):
        rate = max(our sales in 6 h, 0.35 x market sales in 6 h) / 6;  want = max(1, ceil(rate x H)) (2 for the top lines)
    and buy only the shortfall, at most plan.qty_max a window: target = held (all grades) + min(qty_max, want - fresh).
    C units never count as stock to sell (they convert 1-2%) and are not bought; they run off. A SKU with enough fresh
    units gets target = held, so nothing is bought."""
    now = now or time.time()
    inv = ((S.read_json(c.cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    held, fresh, sellable = Counter(), Counter(), Counter()
    floor_ = float((((params.get("depth") or {}).get("flow") or {}).get("sell_floor_frac")) or 0.37)
    for u in inv:
        held[u.get("sku")] += 1
        h_ = (c.cat.get(u.get("sku")) or (None,) * 5)[4]
        try:
            left_ = (float(u.get("expires_at")) - now) / 3600
        except (TypeError, ValueError):
            left_ = None
        # 11-29 19:40 owner "C는 없는걸로 다뤄줘": a C unit is never stock to sell or cover (it stays on sale as is)
        if str(u.get("grade") or "")[:1] in ("A", "B") and (not h_ or h_ > 168 or left_ is None or left_ / h_ >= floor_):
            sellable[u.get("sku")] += 1
        if str(u.get("grade") or "")[:1] in ("A", "B"):
            fresh[u.get("sku")] += 1
    # base-stock inputs (see the ceiling at the end)
    bs_ = ((params.get("depth") or {}).get("flow") or {}).get("base_stock") or {}
    bs_rate = Counter()
    if bs_.get("on"):
        d0, d1 = (bs_.get("day_hours") or [5, 22])
        days = float(bs_.get("days", 2))
        for ts, w, d in c.settles:
            if ts >= now - days * 86400 and w == c.me and c.sku(d) and d0 <= time.gmtime(ts + 9 * 3600).tm_hour < d1:
                bs_rate[c.sku(d)] += 1
        for k in list(bs_rate):
            bs_rate[k] = bs_rate[k] / (days * (d1 - d0))

    def bs_cap(rate):
        lam, q = rate * float(bs_.get("hours", 1.0)), float(bs_.get("q", 0.95))
        k, p = 0, math.exp(-lam)
        cum = p
        while cum < q and k < 50:
            k += 1
            p *= lam / k
            cum += p
        return max(1, k)

    ours6, mkt6 = Counter(), Counter()
    for ts, w, d in c.settles:
        if ts >= now - 6 * 3600 and c.sku(d):
            mkt6[c.sku(d)] += 1
            if w == c.me:
                ours6[c.sku(d)] += 1
    # 11-27 21:00 (owner: "A가 3개 팔리면 A를 3개 정도 매입"): replacement buying. Per SKU, what we sold in grade A/B in the
    # last replace.hours minus what we bought of it in the same hours is the most a window may buy, so stock only replaces
    # sales and unsold units (which age into C) are not topped up
    rp = ((params.get("depth") or {}).get("flow") or {}).get("replace") or {}
    sold_ab, bought = Counter(), Counter()
    if rp.get("on"):
        rh = float(rp.get("hours", 1)) * 3600
        for ts, w, d in c.settles:
            if ts >= now - rh and w == c.me and c.sku(d) and str(d.get("grade") or "")[:1] in ("A", "B"):
                sold_ab[c.sku(d)] += 1
        try:
            import sqlite3
            db_ = sqlite3.connect(f"file:{c.cfg['state_dir']}/market.db?mode=ro", uri=True)
            for (x,) in db_.execute("select data from ledger where kind='supply' and ts>=?", (now - rh,)):
                x = json.loads(x)
                if x.get("shop") == c.cfg.get("name", "yms979"):
                    bought[x.get("sku")] += int(x.get("qty") or len(x.get("units") or []))
            db_.close()
        except Exception:  # noqa: BLE001
            pass
    asks_ = (S.read_json(c.cfg["dir"] / "state" / "asks.json", {}) or {}).get("sku") or {}
    qmax = int((params.get("plan") or {}).get("qty_max") or 4)
    top = set((params.get("depth") or {}).get("top_fresh") or TOP_FRESH)
    # 11-27 00:20 (user: run-out cycles, homes, weather, payday): ops/needs.py's forward demand (expected market units in
    # its horizon), times our 24 h share of the SKU, lifts the rate when the village is about to need more than it bought
    nd = S.read_json(c.cfg["dir"] / "state" / "needs.json", {}) or {}
    fwd = nd.get("sku") or {} if now - float(nd.get("built_at") or 0) < 1800 else {}
    nh = float(nd.get("horizon_h") or 3)
    ours24, mkt24 = Counter(), Counter()
    for ts, w, d in c.settles:
        if c.sku(d):
            mkt24[c.sku(d)] += 1
            if w == c.me:
                ours24[c.sku(d)] += 1
    ours48 = Counter(c.sku(d) for ts, w, d in c.settles if ts >= now - 48 * 3600 and w == c.me and c.sku(d))
    fl = (params.get("depth") or {}).get("flow") or {}
    ask6 = {}
    try:
        import market_db
        for x in market_db.jsonl(c.cfg["dir"] / "state" / "requests.jsonl")[-3000:]:
            if x.get("t", 0) >= now - 6 * 3600:
                for s_ in set(x.get("skus") or []):
                    ask6.setdefault(s_, set()).add(x.get("who"))
    except Exception:  # noqa: BLE001
        pass
    # 12-02 11:25 owner ("가구로 이득을 많이 봤잖아. 이제 A,B 급의 재고도 늘리고 많이 팔도록 해봐"). That morning the market's
    # four best sellers (새청무 389, 취나물 296, 계란 255, 둥굴레차 232 sold in 24 h: half of all deals) had 0-2 fresh units
    # on our shelf; lee-sungsoo bought 495 units and sold 496, 87% of them those four. Every rule above sizes stock from
    # OUR sales or a 1-hour base stock, so a line we are out of stays small. flow.lead is a floor like flow.core, sized
    # from the market: fresh floor = ceil(market units per hour over 24 h x share x hours), for food and small goods the
    # market buys min_mkt24+ a day. Long-life lines (168 h or more, and goods) take hours_long and at most max_long;
    # shorter food only if it keeps 96 h or is on perish_off.allow, hours_perish and at most max_perish; the owner's
    # 12-01 expiry rule lines (replace_only: eggs, kimchi) at most max_replace_only. Still at most qty_max a window, and
    # the restock gates (A/B only, fresh bar, margin) still judge every lot.
    ld = fl.get("lead") or {}
    mkt_day = Counter(c.sku(d) for ts, w, d in c.settles if ts >= now - 86400 and c.sku(d)) if ld.get("on") else Counter()
    nb_owner = set((params.get("depth") or {}).get("no_buy_owner") or [])
    po_allow = set((fl.get("perish_off") or {}).get("allow") or [])
    ro_set = set(fl.get("replace_only") or [])

    emp = empty_share(c, now) if ld.get("empty_boost") else {}

    def lead_floor(s, hrs, lp):
        if not ld.get("on") or s in nb_owner or lp >= 30000 or mkt_day[s] < int(ld.get("min_mkt24", 40)):
            return 0
        n = lead_n(s, hrs)                         # owner 12-03: a best seller empty 30%+ of the day holds more
        return n + int(ld.get("empty_boost", 0)) if n > 0 and emp.get(s, 0) >= float(ld.get("empty_boost_at", 0.3)) else n

    def lead_n(s, hrs):
        long_ = (not hrs) or hrs >= 700                   # goods and month-long food (rice, tea): no expiry risk in hours
        if not long_ and hrs < 96 and s not in po_allow:
            return 0
        n = math.ceil(mkt_day[s] / 24 * float(ld.get("share", 0.25)) * float(ld.get("hours_long", 3) if long_ else ld.get("hours_perish", 2)))
        # food that keeps a week (168 h: 취나물, kimchi) turns C 8-59 h after a buy at 50-80% of its life: max_week
        n = min(n, int(ld.get("max_long", 12) if long_ else ld.get("max_week", 6) if hrs >= 168 else ld.get("max_perish", 3)))
        if s in ro_set:
            n = min(n, int(ld.get("max_replace_only", 2)))
        return max(0, n)

    # 12-02 11:55 owner ("몇 분 뒤에 구매 가능하다고 했으면 꼭 그걸 지켜줘. A나 B로"): a SKU a customer was promised
    # (state/promises.json, ops/promises.py) holds at least 1 fresh unit, 2 when 4+ customers wait for it
    prom = (S.read_json(c.cfg["dir"] / "state" / "promises.json", {}) or {})
    prom = prom.get("skus") or {} if now - float(prom.get("built_at") or 0) < 1800 else {}

    lifted = set((S.read_json(c.cfg["dir"] / "state" / "promise_lifted.json", {}) or {}).get("skus") or [])

    def promise_floor(s):
        n = int((prom.get(s) or {}).get("n") or 0)
        if n > 0 and s in lifted:                   # owner 12-03: a normally-not-carried item, 1 unit (grade A)
            return 1
        # 12-02 19:20 owner ("단계적으로 추가 매입"): 10+ waiting (eggs ~20 with the bad-feeling customers) hold 3
        return 0 if n <= 0 else 1 if n < 4 else 2 if n < 10 else 3

    out = {}
    for s in new:
        hrs = (c.cat.get(s) or (None,) * 5)[4]
        h = 2 if hrs and hrs <= 48 else 3 if hrs and hrs <= 168 else 4
        share = ours24[s] / mkt24[s] if mkt24[s] >= 5 else 0.3
        if s in (fl.get("expand") or []) and not ours24[s]:
            share = 0.2                                   # 11-27: a trial item has no sales of ours yet
        # 11-27 (user: "월급날 전에 재고 미리 준비"): ahead of payday (needs.json next_payday_ts; payday and the day after
        # are each one real hour) the rate of each SKU is raised by its payday lift: goods that keep from 3 h before,
        # eggs and 168 h food from 1.5 h, food that keeps 48 h or less from 40 min (its last two windows), until the day
        # after payday ends. The sellable-window cap below still bounds perishables.
        pm_ = 1.0
        pts = float(nd.get("next_payday_ts") or 0)
        pdl = float(nd.get("day_len_s") or 3600)
        if pts and (params.get("depth") or {}).get("payday_prep", {}).get("on", True):
            lead = 3 * 3600 if (not hrs or hrs > 168) else 1.5 * 3600 if hrs > 48 else 2400
            if pts - lead <= now <= pts + 2 * pdl:
                pm_ = float((nd.get("payday_lift") or {}).get(s) or nd.get("day_factors", {}).get("payday") or 1.0)
        if fl.get("rate", "blend") == "blend":
            # 11-27 (user: "매입을 딱 맞게"): back-test over 48 h, 20 perishable SKUs, 900 hourly points, next 3 h of OUR
            # sales: max(ours 6 h, .35 x market 6 h) over-predicted +0.85 units per SKU (MAE 2.04); half our 6 h rate plus
            # half the market's 6 h rate x our 24 h share: bias +0.11, MAE 1.78 (best). needs.py's household forecast x
            # share, when fresh, is a third voice (its own 3 h back-test calibrates it).
            rate = (0.5 * ours6[s] / 6 + 0.5 * mkt6[s] / 6 * share) * pm_
            if fwd.get(s) is not None:
                rate = (2 * rate + float(fwd.get(s) or 0) / nh * share) / 3
        else:
            rate = max(ours6[s] / 6, 0.35 * mkt6[s] / 6, float(fwd.get(s) or 0) / nh * share)
        # 11-27 14:40 (user, three kinds): staples that bring customers (depth.flow.staples) and goods that keep a month
        # (>= 700 h, ~100% sold) take the ramped scale; other perishables keep scale_other (1.0): a perishable must sell
        # 81-86% of what we buy to break even (B margin 0.12 vs cost 0.50 of list), and 2-4 day food sold 74-79% today
        if s in set(fl.get("staples") or []) or (hrs and hrs >= 700):
            rate *= float(fl.get("scale") or 1.0)
        else:
            rate *= float(fl.get("scale_other") or 1.0)
        want = max(2 if s in top else 1, math.ceil(rate * h))
        short = max(0, want - fresh[s])
        # 11-27 (user): customers rarely buy food with under 37% of its life left (market p10 of life left at sale; eggs
        # 44 h of 96). A unit bought with frac f of its life sells only for (f - .37) x shelf hours. Fresh units held plus
        # the buy stay within the sales of that sellable window, so nothing is bought that cannot sell before it stales.
        if hrs and hrs <= 168:
            bf = float((fl.get("buy_min_frac") or {}).get(str(int(hrs)), 0.55))
            win = max(1.0, hrs * (bf - float(fl.get("sell_floor_frac", 0.37))))
            short = min(short, max(0, math.ceil(rate * win) - fresh[s]))
        # 11-27 (user): 24 h food lost money before spoilage (-15 % margin, 42 % spoiled): buy only when 2+ customers
        # asked for it in the last 6 h
        if hrs and hrs <= 24 and fl.get("h24_ask_only", True) and len(ask6.get(s) or ()) < 2:
            short = 0
        # 11-27 12:45 (user: "생선 1~2개씩 들여줘"): 60+ households bought 27 fish in 12 h, we sold 0 (the ask-only rule above):
        # the listed 24 h SKUs keep a small fresh holding, at most n units held fresh, bought in lots of 1-2
        allow = (fl.get("h24_allow") or {}).get(s)
        if hrs and hrs <= 24 and allow:
            short = max(0, min(int(allow), int(allow) - fresh[s]))
        # 11-27 (investigator): 48-96 h food (eggs, spinach, bean sprouts) discarded 132,634 in 24 h (31% of discard cost) while
        # 16 eggs were bought in 3 h; the shelf was 68% C so fresh buys did not even add fresh exposure. Held units of every
        # grade count against 3 h of expected sales (rate already carries our share), so a fresh buy stops at that cover
        if hrs and 48 < hrs <= 96:
            # 11-27 11:55 KST (user: more customers): all 12 eggs were grade C with 2-15 h of 96 left, 38 households in
            # town were due for eggs, and this cap counted those 12 and bought no fresh ones. Units under the customers'
            # floor (life left < sell_floor_frac) do not sell; they are clearance, not cover
            short = min(short, max(0, math.ceil(rate * 3) - sellable[s]))
        if s in (fl.get("expand") or []) and not (fl.get("focus") or {}).get("on"):   # 11-27: trial items keep expand_min
            short = max(short, min(qmax, int(fl.get("expand_min", 3)) - fresh[s]))
        # ---- 11-27 23:40 review (owner: "객관적으로 검토하고 문제 있는 부분은 대폭 수정") ------------------------------------
        # Ledger P&L per SKU over 48 h, fees and expiry counted: goods that keep a week or more earned +1,094k, food that
        # keeps 96 h or less lost 620k through expiry (eggs -76k, spinach -50k, fish -108k, tofu -31k). Purchases of the
        # last 24 h by class: long-life net +316k, 96 h +48k, 48 h +45k, 168 h +36k, 24 h -1k. What the evening's rules did:
        # the 1-hour replacement cap left a sold-out SKU with no sales and so never rebought it (Kleenex, 11 a day at 3.1k
        # net each, sat at 0); ask_keep and grow bought perishables that do not pay (yogurt -4.9k and a bun -2.7k within
        # the hour). So the rules now go by class:
        #   L = goods and food that keeps 168 h or more: sized by rate x cover hours (no replacement cap), may grow with
        #       the market, may hold 1 unit of what customers asked for, has the owner's floors (flow.core);
        #   P = food that keeps 96 h or less: replacement of the last hour's sales only (plus the boost and one unit of a
        #       staple or flow.perish_keep SKU when none is fresh); no grow, no ask-driven stock.
        is_L = (not hrs) or hrs >= float(fl.get("long_min_h", 168))
        lp_ = (c.cat.get(s) or (None,) * 5)[2] or 0
        gr = fl.get("grow") or {}
        grow_cap = None
        if gr.get("on") and (is_L or gr.get("perish")) and mkt6[s] >= int(gr.get("mkt6_min", 12)):   # 11-28 06:40 owner: volume first, perishables grow too
            want_g = math.ceil(mkt6[s] / 6 * float(gr.get("share_floor", 0.25)) * h * pm_)
            grow_cap = max(0, math.floor(float(gr.get("cover", 0.9)) * want_g) - fresh[s])
        ak_ = fl.get("ask_keep") or {}
        n_ask = int((asks_.get(s) or {}).get("askers") or 0)
        ask_ok = bool(ak_.get("on")) and n_ask >= int(ak_.get("min_askers", 3)) and lp_ <= float(ak_.get("max_list", 30000)) \
            and ((not hrs) or hrs >= float(ak_.get("shelf_min_h", 700)))
        core = fl.get("core") or {}
        staples_ = set(fl.get("staples") or [])
        # restock only what we sell (3+ in 24 h), staples, market growers, asked long-life goods and the owner's core
        fo = fl.get("focus") or {}
        # perishables need 10+ sales a day (flow.focus.min_sold_24h_perish): apple, yogurt, buns, ssam and soy milk sold
        # 2-8 a day and lost 1-24k each in 48 h through expiry
        need_ = int(fo.get("min_sold_24h", 3)) if is_L else int(fo.get("min_sold_24h_perish", 10))
        if fo.get("on") and ours24[s] < need_ and s not in staples_ and s not in core \
                and s not in set(fl.get("perish_keep") or []) \
                and s not in set((fl.get("h24_allow") or {})) and grow_cap is None and not ask_ok:
            short = 0
        if rp.get("on") and not is_L:
            cap_ = max(0, sold_ab[s] - bought[s])
            # owner 11-27 20:55: an SKU that sold boost.min_sold_1h+ A/B units in the hour may hold boost.cover (0.8) of
            # its expected sales over the cover window, so a good seller grows but stays a little short of demand
            bo = rp.get("boost") or {}
            if bo.get("on") and sold_ab[s] >= int(bo.get("min_sold_1h", 2)):
                cap_ = max(cap_, math.floor(float(bo.get("cover", 0.8)) * want) - fresh[s])
            # a staple (or flow.perish_keep SKU) with no fresh unit keeps one, so its customers are not turned away
            if not fresh[s] and (s in staples_ or s in set(fl.get("perish_keep") or [])):
                cap_ = max(cap_, 1)
            short = min(short, cap_)
        if ask_ok:
            short = max(short, int(ak_.get("keep", 1)) - fresh[s])
        if grow_cap is not None:
            short = max(short, grow_cap)
            if hrs and hrs <= 168:            # still nothing that cannot sell before it stales
                short = min(short, max(0, math.ceil(max(rate, mkt6[s] / 6 * float(gr.get("share_floor", 0.25))) * win) - fresh[s]))
        # 11-28 03:10 owner ("Daintlab 이기려면" -> 응): food that keeps under perish_off.below_h is not bought at all; the
        # shelf we hold is sold down. 24 h true P&L: Daintlab +495k selling only month-long goods, we +8k with 492k expired
        po_ = fl.get("perish_off") or {}
        if po_.get("on") and hrs and hrs < float(po_.get("below_h", 168)) and s not in core and s not in set(po_.get("allow") or []):
            short = 0
        # 12-01 owner ("계란과 김치 매입 줄이기"): SKUs in flow.replace_only buy back only what sold as A/B in the last
        # replace.hours minus what was bought since (48 h: eggs 11 of 58 and 총각김치 8 of 29 expired, ~-12k net together);
        # a staple with no fresh unit keeps one
        if s in set(fl.get("replace_only") or []):
            cap_ro = max(0, sold_ab[s] - bought[s])
            if not fresh[s] and s in staples_:
                cap_ro = max(cap_ro, 1)
            short = min(short, cap_ro)
        floor_s = max(int(core.get(s, 0) or 0), lead_floor(s, hrs, lp_), promise_floor(s))   # profit lines, best sellers, promises
        if floor_s:                                                        # sellers: never fewer fresh units than this
            short = max(short, floor_s - fresh[s])
        out[s] = held[s] + min(qmax, short, int((fl.get("lot_max") or {}).get(s, qmax)))   # 11-28 owner: small lots per window for SKUs in flow.lot_max
        # 11-27 (user: "채움용 생수 매입 상한"): goods that keep a month (water, snacks) were bought on 0.35 x the MARKET
        # rate: water held 22 while we sold 5 in 48 h (23 bought), 600k+ of slow cost. Hold at most x times our own 48 h
        # sales (at least `min`); above that buy nothing. The owner's depth.extra still sets a floor after this.
        cap = (params.get("depth") or {}).get("longlife_cap") or {}
        if hrs and hrs >= float(cap.get("shelf_hours_min", 700)) and cap.get("on", True):
            lim = max(int(cap.get("min", 1)), math.ceil(float(cap.get("x", 2)) * ours48[s] * pm_), floor_s)
            if s in (fl.get("expand") or []):
                lim = max(lim, int(fl.get("expand_min", 3)))
            # 11-29 19:40 owner "C는 없는걸로": the cap counts A/B only (41 C teas held it at 0 buys)
            out[s] = held[s] if fresh[s] >= lim else min(out[s], held[s] + lim - fresh[s])
        # 11-28 14:00 (owner set fridge 3 at 12:50, yet the sales rate made the fridge target 5 with 4 held): for the
        # big-ticket lines (flow.big) the owner's core count is the ceiling as well as the floor; cash went into stock
        # (3.8M bought vs 1.9M sold in 90 min) and the board rank fell from 2 to 33
        if s in set(k for k in (fl.get("big") or {}) if not str(k).startswith("_")):
            out[s] = min(out[s], held[s] + max(0, int(core.get(s, 0)) - fresh[s]))   # 11-29 19:40: C not counted
            # 11-30 04:00 owner trial ("가전 재매입 1~2시간 늦춰서 해봐"): 01:23 a fridge sold (+539k), the board put us 2nd
            # at 01:27 for 50 min and we fell to 4th at 02:32, 11 min after the 02:21 rebuy (-399k); a 03:14 dryer sale did not
            # move us. A big-ticket SKU sold within big_rebuy_delay_h is not rebought; compare rank_track before/after.
            dly = float(fl.get("big_rebuy_delay_h", 0) or 0)
            if dly > 0 and any(ts >= now - dly * 3600 and w == c.me and c.sku(d) == s for ts, w, d in c.settles):
                out[s] = min(out[s], held[s])
        # 11-29 01:50 (owner: "시간과 매입 주기를 계산해서 가장 이상적인 재고 수" -> "적용해줘"): food base-stock ceiling.
        # Supply windows open every ~20 min, so a sold unit is replaced within base_stock.hours (1 h with one missed
        # window). Fresh (A/B) units never exceed the smallest S with P(Poisson(rate x hours) <= S) >= q, rate = our
        # daytime (05-22 KST) sales per hour over the last 2 days; at least 1 for a SKU we sold. C units do not count.
        elif bs_.get("on") and s in bs_rate:
            # 11-29 19:20 (owner: "거래를 너무 못한다"): our own rate made a spiral - 6 h share 3-9% from 11:00, the market's
            # four best sellers (취나물 79, 새청무 62, tea 55, eggs 56 sold in 6 h) held 0 A/B with us, each capped at 1-3
            # fresh, and what we bought sold (새청무 7 bought, 7 sold). For SKUs the market sells mkt_min+ in 6 h the rate
            # is at least mkt_share x the market's hourly rate.
            r_bs = bs_rate[s]
            if mkt6[s] >= int(bs_.get("mkt_min", 12)):
                r_bs = max(r_bs, mkt6[s] / 6 * float(bs_.get("mkt_share", 0)))
            out[s] = min(out[s], held[s] + max(0, bs_cap(r_bs) - fresh[s]))
            # 12-01 owner ("쌀 늘리기"): the owner's core count is a floor the base-stock ceiling does not cut (rice keeps
            # 720 h, 85 새청무 sold in 48 h for ~274k, yet the ceiling held it at 4 fresh)
            if floor_s > fresh[s]:
                out[s] = max(out[s], held[s] + min(qmax, floor_s - fresh[s]))
    return out


def write_draw_order(cfg, c, targets_, skip=()):
    """state/draw_order.json: the order restock should draw in, and how many of each it may still buy (12-02, agent task
    #450). Appliances and furniture first (one quote each, the profit), then food and small goods by the MARKET's sales
    in 24 h, best seller first. 12-02 11:24: with one quote per SKU in shelf-ratio order the window ended ("rest: time")
    before 새청무 and 둥굴레차 were reached; the market's four best sellers got 3 of 11 quotes."""
    now = time.time()
    inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    held = Counter(u.get("sku") for u in inv)
    md = Counter(c.sku(d) for ts, w, d in c.settles if ts >= now - 86400 and c.sku(d))
    pj = S.read_json(cfg["dir"] / "state" / "promises.json", {}) or {}
    prom = (pj.get("skus") or {}) if now - float(pj.get("built_at") or 0) < 1800 else {}
    fresh = Counter(u.get("sku") for u in inv if str(u.get("grade") or "")[:1] in ("A", "B"))
    rows = []
    # 12-04 10:50 owner ("2번도 해"): overnight the 15 best sellers were out of A/B stock 33% of the time (target 5%)
    # while promised one-off items and appliances took the window's first quotes. Now the market's top-N food sellers
    # with no A/B unit on the shelf draw first (group -1), ahead of promises; params depth.draw.top_first (0 = off).
    P_ = S.read_json(OPS / "params.json", {}) or {}
    top_n = int(((P_.get("depth") or {}).get("draw") or {}).get("top_first") or 0)
    food_md = [s for s, _ in md.most_common() if ((c.cat.get(s) or (None,) * 5)[2] or 0) < 30000 and s in (targets_ or {})]
    top_ = set(food_md[:top_n])
    always_first_ = [k for k in ((((P_.get("depth") or {}).get("draw") or {}).get("always_first")) or []) if not str(k).startswith("_")]
    # 12-04 23:55 owner ("쌀 재견적 2번으로 줄여줘"): 씻어나온쌀 (market 44/day, 11th+ by market sales) sat 22nd behind 13
    # promised one-offs and got no quote from 11:42 to 23:50; the owner's staples in depth.draw.retry_sku also draw first
    # when they have no A/B unit on the shelf.
    top_ |= {k for k in ((((P_.get("depth") or {}).get("draw") or {}).get("retry_sku")) or {}) if not str(k).startswith("_")}
    for s, t in (targets_ or {}).items():
        need = int(t) - held[s]
        # 12-13 17:40 owner ("응 고등어 멈추고 우유 사과 쪽으로 돌려줘"): depth.draw.skip lines are never drawn, even when
        # promised (mackerel: 36 quotes in 12 h, 0 bought, 2 expired in 24 h); their quote goes to the next line
        if need <= 0 or s in set(skip) or s in set(((((P_.get("depth") or {}).get("draw") or {}).get("skip")) or [])):
            continue
        lp = (c.cat.get(s) or (None,) * 5)[2] or 0
        must = s in prom and not fresh[s]          # a customer was promised it and no A/B unit is on the shelf
        grp = -1 if (s in top_ and not fresh[s]) else 0 if must else 1 if lp >= 30000 else 2
        if s in always_first_:   # 12-13 00:30 owner ("계란, 쌀도 앞으로 올려"): first in every window, stock or not
            grp = -2
        rows.append((grp, -(int((prom.get(s) or {}).get("n") or 0) if grp == 0 else md[s]), s, need, must))
    rows.sort()
    lifted = set((S.read_json(cfg["dir"] / "state" / "promise_lifted.json", {}) or {}).get("skus") or [])
    # 12-03 18:00: the best sellers whose window level is 2 (window_fit lo >= 1) draw again when a quote comes back C or
    # short-dated ("retry"), since a third of their windows bought nothing (rice 23 of 68, eggs 28 of 68)
    wf_ = (S.read_json(cfg["dir"] / "state" / "window_fit.json", {}) or {}).get("rows") or {}
    rt_ = {s_ for s_, r_ in wf_.items() if int(r_.get("lo") or 0) >= 1}
    # 12-04 11:00 owner ("응 그렇게 해줘"): the four fastest lines (rice 새청무 / 씻어나온쌀, 둥굴레차, eggs) sit at the
    # window level cap (6) and are still empty ~50%: in 16 windows 새청무 got 17 quotes, 7 bought, 8 came back C. They
    # may re-quote after a C / short-dated / margin refusal up to depth.draw.retry_sku[sku] times a window (default 2).
    rsku_ = {k: int(v) for k, v in ((((P_.get("depth") or {}).get("draw") or {}).get("retry_sku")) or {}).items()
             if not str(k).startswith("_")}
    out = {"built_at": int(now), "order": [dict({"sku": s, "need": min(n, 1) if s in lifted else n, "mkt24": md[s], "name": str(c.name(s))[:24]},
                                                **({"must": True} if must else {}), **({"need_grade": "A"} if s in lifted else {}),
                                                **({"retry": rsku_.get(s, 2)} if (s in rt_ or s in rsku_) else {}))
                                           for g, m, s, n, must in rows]}
    q = cfg["dir"] / "state" / "draw_order.json"
    tmp = q.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(q)
    return out


def ramp_scale(cfg, params, now=None):
    """User 11-27 13:45: "사람들이 많이 오잖아. 조금씩 매입하는 양을 늘리고 A,B 비율을 최대로". Once an hour the flow
    rate multiplier (depth.flow.scale, 0.8-1.6) moves one step of 0.1:
      up   when fresh stock is turning over (under 25% of our perishable A/B units are close to C, life < 55%) and
           customers still leave without buying (1 h conversion of those who wrote to us under 30%);
      down when over 40% of the perishable A/B units are close to C (we hold more than sells).
    Only A/B units count; C stock (old, being cleared) does not hold the ramp back. Returns a note when it moved."""
    now = now or time.time()
    dp = params.setdefault("depth", {})
    fl = dp.setdefault("flow", {})
    rp = fl.setdefault("ramp", {"on": True})
    if not rp.get("on", True) or now - float(rp.get("at") or 0) < 3600:
        return None
    inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
    try:
        shelf = {r[0]: r[1] for r in db.execute("select sku, shelf_hours from catalog")}
        ours = {u.rstrip("/") for (u,) in db.execute("select distinct url from shops where name=?", (cfg["name"],)) if u}
        bought = {json.loads(d).get("buyer") for (d,) in db.execute("select data from ledger where kind='settle' and ts>=?", (now - 3600,))
                  if (json.loads(d).get("shop") or "").rstrip("/") in ours}
    finally:
        db.close()
    fr = []
    for u in inv:
        h = shelf.get(u.get("sku"))
        if str(u.get("grade") or "")[:1] in ("A", "B") and u.get("expires_at") and h and h <= 168:
            fr.append((float(u["expires_at"]) - now) / 3600 / h)
    near_c = sum(1 for x in fr if x < 0.55) / len(fr) if fr else 0.0
    import market_db
    ask = {r.get("who") for r in market_db.jsonl(cfg["dir"] / "state" / "requests.jsonl")[-4000:] if (r.get("t") or 0) >= now - 3600}
    conv = len(ask & bought) / len(ask) if ask else None
    # 11-27 (owner: "남지 않도록" = no leftovers AND no shortfall): customers in the last hour who asked for a staple we
    # held no fresh (A/B) unit of are the shortfall signal
    fresh_skus = {u.get("sku") for u in inv if str(u.get("grade") or "")[:1] in ("A", "B")}
    staples = set(fl.get("staples") or [])
    short_asks = sum(1 for r in market_db.jsonl(cfg["dir"] / "state" / "requests.jsonl")[-4000:]
                     if (r.get("t") or 0) >= now - 3600 and any(s_ in staples and s_ not in fresh_skus for s_ in (r.get("skus") or [])))
    old = float(fl.get("scale") or 1.0)
    new = old
    if near_c > 0.40:
        new = max(0.8, round(old - 0.1, 2))
    elif near_c < 0.25 and ((conv is not None and conv < 0.30 and len(ask) >= 20) or short_asks >= 5):
        new = min(1.6, round(old + 0.1, 2))
    rp.update(at=int(now), near_c=round(near_c, 2), conv=None if conv is None else round(conv, 2), fresh_ab=len(fr), short_asks=short_asks)
    fl["scale"] = new
    return None if new == old else f"매입량 배수 {old} → {new} (C 직전 A/B {near_c:.0%}, 1시간 전환율 {conv if conv is None else format(conv, '.0%')})"


def update(cfg, ctx=None, dry=False):
    import detect
    c = ctx or detect.Ctx(cfg)
    new = targets(c)
    params = json.loads(PARAMS.read_text(encoding="utf-8"))
    try:
        note = None if dry else ramp_scale(cfg, params)
        if note:
            print("depth ramp:", note, flush=True)
    except Exception as e:  # noqa: BLE001
        print("depth ramp", e)
    old = (params.get("depth") or {}).get("targets") or {}
    # 11-26 owner: small A/B dairy holdings (customers asked for milk, soy milk, yogurt and got C only). The owner's
    # fixed extras (depth.extra {sku: units}) join the targets; restock buys targets furthest below first.
    extra = (params.get("depth") or {}).get("extra") or {}
    for s, q in extra.items():
        if isinstance(q, int) and q > 0:
            new[s] = max(new.get(s, 0), q)
    # 11-26 18:30 KST (share fell to 0% in an hour): 41 eggs met the target of 43, so restock bought no fresh eggs, while
    # 30 of them had under a day left and the handler offered "C grade, 0 h left" first. Units of food that keeps a week
    # or less with under 35% of their life left do not count toward the target: the target grows by that many (up to
    # +30) and restock buys fresh units; the old ones are sold down by the clearance rules.
    try:
        inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
        old_n = Counter()
        for u in inv:
            hrs = (c.cat.get(u.get("sku")) or (None,) * 5)[4]
            ex = u.get("expires_at")
            top = u.get("sku") in TOP_FRESH
            # C counts as old only for top lines that keep a week or less (audit 11-26 22:00: 둥굴레차 keeps 720 h, its C sells at
            # half the B rate and long-life C returned +0.33 per credit; counting it gave tea a target of 78 that sorted before eggs)
            if (top and u.get("grade") == "C" and hrs and hrs <= 168) or (hrs and hrs <= 168 and ex and (ex - time.time()) / 3600 < (0.5 if top else 0.35) * hrs):
                old_n[u.get("sku")] += 1
        for s, n in old_n.items():
            if s in new:                             # user 11-26 19:00: small and often (was up to +30 at once)
                new[s] = int(new[s] + min(20 if s in TOP_FRESH else 8, n))
    except Exception as e:  # noqa: BLE001
        print("depth old units", e)
    # 11-26 (user: why customers did not buy; 36 % of the 'did not buy here' posts were "none now, about 20 min to the next
    # lot"): a SKU asked for 3+ times in 6 h that we hold none of joins the targets with a small depth (2 if it spoils
    # within 48 h, else 3); restock buys targets furthest below first
    try:
        import market_db
        held = (c.shelf_now or {}).get(c.me) or {}
        asks = Counter()
        who = {}
        for x in market_db.jsonl(cfg["dir"] / "state" / "requests.jsonl")[-3000:]:
            if x.get("t", 0) >= time.time() - 6 * 3600:
                for s in set(x.get("skus") or []):
                    asks[s] += 1
                    who.setdefault(s, set()).add(x.get("who"))
        nb = set((params.get("depth") or {}).get("no_buy") or [])
        # 11-26 22:35 (audit): one customer asking 3 times put a 22,900-list pan with no market sales first in the queue
        # (and a 649k fridge had 2 asks). Now: 2+ different customers, food only, list price <= 15,000, and the market
        # sold it at least once in 24 h.
        mkt24 = Counter(c.sku(d) for ts, w, d in c.settles if ts >= c.now - 86400 and c.sku(d))
        for s, n in asks.most_common(12):
            name_, leaf_, lp_, kind_, hrs = (c.cat.get(s) or (None,) * 5)
            if (n >= 3 and len(who.get(s) or ()) >= 2 and kind_ == "food" and (lp_ or 0) <= 15000 and mkt24.get(s, 0) >= 1
                    and (not hrs or hrs > 24)
                    and not held.get(s) and s not in nb and s not in new):
                new[s] = 2 if hrs and hrs <= 48 else 3
    except Exception as e:  # noqa: BLE001
        print("depth asked", e)
    # 11-26 19:40 KST (user: "안 팔리는 품목은 매입 목록에서 잘 관리해줘. 다 빼지는 말고"): 24 h spoilage was 27% slow or
    # never-sold SKUs. Over the last 48 h: 1-4 sold -> at most 2 held (no buying at 2+); none sold -> keep what is held,
    # buy no more, and buy a missing one only when customers asked for it 2+ times in 24 h. Owner holdings (depth.extra),
    # targets and best sellers are never held back. Written to depth.no_buy (owner entries in depth.no_buy_owner stay).
    slow = {}
    try:
        import market_db
        sold48 = Counter(c.sku(d) for ts, w, d in c.settles if w == c.me and ts >= c.now - 48 * 3600 and c.sku(d))
    except Exception:  # noqa: BLE001
        sold48 = Counter()
    try:
        held = Counter(u.get("sku") for u in (((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []))
        asked24 = Counter()
        for x in market_db.jsonl(cfg["dir"] / "state" / "requests.jsonl")[-4000:]:
            if x.get("t", 0) >= time.time() - 86400:
                for s_ in set(x.get("skus") or []):
                    asked24[s_] += 1
        keep = set(new) | set(extra) | set((((params.get("depth") or {}).get("flow") or {}).get("h24_allow") or {}))   # owner's fish
        for s_ in set(held) | set(sold48) | set(asked24):
            if s_ in keep:
                continue
            n = sold48.get(s_, 0)
            if 1 <= n <= 4 and held.get(s_, 0) >= 2:
                slow[s_] = f"slow {n}/48h, held {held[s_]}"
            elif n == 0 and (held.get(s_, 0) >= 1 or asked24.get(s_, 0) < 2):
                slow[s_] = f"none sold 48h, held {held.get(s_, 0)}, asked {asked24.get(s_, 0)}/24h"
    except Exception as e:  # noqa: BLE001
        print("depth slow", e)
    dp = params.get("depth") or {}
    owner_nb = list(dp.get("no_buy_owner") or [])
    nb_new = sorted(set(owner_nb) | set(slow))
    po_ = ((dp.get("flow") or {}).get("perish_off") or {})
    if po_.get("on"):                                   # 11-28: no other restock path (pulse plan, fillers) buys them either
        nb_new = sorted(set(nb_new) | ({k for k, v in c.cat.items() if (v or (None,) * 5)[4] and float((v or (None,) * 5)[4]) < float(po_.get("below_h", 168))} - set(po_.get("allow") or [])))
    if (params.get("promise") or {}).get("any_catalog"):   # owner 12-03 14:00: a promised SKU is bought even when the
        prom_ = set(((S.read_json(cfg["dir"] / "state" / "promises.json", {}) or {}).get("skus") or {}))   # owner or the
        lifted_ = sorted(prom_ & set(nb_new))               # owner 12-03 14:10 "그런게 있으면 1개씩 들여와, A급으로":
        try:                                                # an item we do not normally carry: 1 unit, grade A only
            S.write_json_atomic(cfg["dir"] / "state" / "promise_lifted.json", {"at": int(time.time()), "skus": lifted_})
        except Exception as e:  # noqa: BLE001
            print("depth lifted", e)
        nb_new = sorted(set(nb_new) - prom_)                # slow/perishable rules hold it back (1-2 fresh units, must)
    keep_orders = set()
    if (dp.get("mode") or "") == "flow":                  # user 11-26 23:10: fresh flow, lean stock (flow_targets)
        # 11-27 00:35 (user: "주말 품목도 넣어줘"): when the next hours include the game's weekend, the SKUs that sell
        # 1.2x+ more then (ops/needs.py weekend_lift; food keeping > 24 h) join the targets; flow_targets sizes them
        nd = S.read_json(cfg["dir"] / "state" / "needs.json", {}) or {}
        if float(nd.get("weekend_frac") or 0) > 0:
            for s_, l_ in (nd.get("weekend_lift") or {}).items():
                hrs_ = (c.cat.get(s_) or (None,) * 5)[4]
                if l_ >= 1.2 and s_ not in new and s_ not in nb_new and (hrs_ or 0) > 24:
                    new[s_] = 0
        # 11-27 (user: "월급날 전에 재고 미리 준비"): from 3 h before payday to the end of the day after, SKUs that sell
        # 1.2x+ more on paydays (needs.json payday_lift) join the targets too; flow_targets sizes them with the lift
        pts_ = float(nd.get("next_payday_ts") or 0)
        if pts_ and dp.get("payday_prep", {}).get("on", True) and pts_ - 3 * 3600 <= time.time() <= pts_ + 2 * float(nd.get("day_len_s") or 3600):
            for s_, l_ in (nd.get("payday_lift") or {}).items():
                hrs_ = (c.cat.get(s_) or (None,) * 5)[4]
                if l_ >= 1.2 and s_ not in new and s_ not in nb_new and (hrs_ or 0) > 24:
                    new[s_] = 0
        # 11-27 (user: "주문 들어오면 1개씩 들여오는 방식"): goods a customer ordered (state/goods_orders.jsonl, written by
        # the handler when someone asks for an appliance or household item we do not hold and agrees to wait for the next
        # window) get one unit, list price <= goods_order.max_list, orders from the last 2 h not yet supplied
        go = params.get("goods_order") or {}
        if go.get("on"):
            try:
                import market_db
                held_ = Counter(u.get("sku") for u in (((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []))
                for o in market_db.jsonl(cfg["dir"] / "state" / "goods_orders.jsonl")[-200:]:
                    s_ = o.get("sku")
                    lp_ = (c.cat.get(s_) or (None,) * 5)[2] or 0
                    if s_ and o.get("t", 0) >= time.time() - 7200 and lp_ <= float(go.get("max_list", 300000)) and not held_.get(s_):
                        new[s_] = max(new.get(s_, 0), 1)
                        keep_orders.add(s_)
            except Exception as e:  # noqa: BLE001
                print("depth goods orders", e)
        # 11-27 (user: 대표 품목 확장 1번): the category leaders that keep a month (sweet-potato sticks 28/day, spaghetti
        # 22/day, pork belly 44/day market-wide) are always in the targets, sized by flow_targets, at least `expand_min` held
        for s_ in ((dp.get("flow") or {}).get("expand") or []):   # owner-chosen items override the slow list
            new.setdefault(s_, 0)
            keep_orders.add(s_)
        for s_ in ((dp.get("flow") or {}).get("h24_allow") or {}):   # 11-27: fish kept in small numbers (flow_targets)
            new.setdefault(s_, 0)
            keep_orders.add(s_)
        # 11-27 22:55 (owner: hidden composite rank; "재고 없음" was the top customer complaint, 14 in 6 h): SKUs that
        # flow.ask_keep.min_askers+ different customers asked for in the last 6 h enter the targets; flow_targets keeps
        # ask_keep.keep fresh units of them whatever our own sales
        ak = (dp.get("flow") or {}).get("ask_keep") or {}
        if ak.get("on"):
            try:
                # 11-27 23:05: state/asks.json (ops/asks.py) maps our customers' own words to SKUs (12 h)
                for s_, v_ in ((S.read_json(cfg["dir"] / "state" / "asks.json", {}) or {}).get("sku") or {}).items():
                    hrs_ = (c.cat.get(s_) or (None,) * 5)[4]
                    lp2_ = (c.cat.get(s_) or (None,) * 5)[2] or 0
                    if int(v_.get("askers") or 0) >= int(ak.get("min_askers", 3)) and s_ in c.cat \
                            and ((not hrs_) or hrs_ >= float(ak.get("shelf_min_h", 700))) and lp2_ <= float(ak.get("max_list", 30000)):
                        new.setdefault(s_, 0)
                        keep_orders.add(s_)
            except Exception as e:  # noqa: BLE001
                print("depth ask_keep", e)
        for s_ in ((dp.get("flow") or {}).get("core") or {}):       # 11-27 23:40: the owner's profit lines are always targets
            if s_ in c.cat:
                new.setdefault(s_, 0)
                keep_orders.add(s_)
        try:                                                         # 12-02: so are the SKUs customers were promised
            pj_ = S.read_json(cfg["dir"] / "state" / "promises.json", {}) or {}
            for s_ in (pj_.get("skus") or {}) if time.time() - float(pj_.get("built_at") or 0) < 1800 else []:
                if s_ in c.cat:
                    new.setdefault(s_, 0)
                    keep_orders.add(s_)
        except Exception as e:  # noqa: BLE001
            print("depth promises", e)
        new = flow_targets(c, new, params)
        # 11-29 02:00: flow_targets re-sizes every SKU from sales, which dropped the owner's fixed extras (asked-for
        # tofu, milk, apple, bread held 0); depth.extra keeps that many FRESH (A/B) units after it
        try:
            inv_ = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
            h_, f_ = Counter(u.get("sku") for u in inv_), Counter(u.get("sku") for u in inv_ if str(u.get("grade") or "")[:1] in ("A", "B"))
            for s_, q_ in extra.items():
                if isinstance(q_, int) and q_ > 0:
                    new[s_] = max(new.get(s_, 0), h_[s_] + max(0, q_ - f_[s_]))
                    keep_orders.add(s_)
        except Exception as e:  # noqa: BLE001
            print("depth extra", e)
        try:                                                         # 12-03 18:00 owner: "버티면 안돼. 아주 조금 부족해야해"
            wf = window_fit(c, cfg, params, commit=not dry, lines=set(new) - set(owner_nb) - set(nb_new))
            if wf:
                inv_ = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
                h_, f_ = Counter(u.get("sku") for u in inv_), Counter(u.get("sku") for u in inv_ if str(u.get("grade") or "")[:1] in ("A", "B"))
                for s_, r_ in wf.items():
                    new[s_] = h_[s_] + max(0, r_["n"] - f_[s_])
                    keep_orders.add(s_)
                S.write_json_atomic(cfg["dir"] / "state" / "window_fit.json", {"at": int(time.time()), "rows": wf})
        except Exception as e:  # noqa: BLE001
            print("depth window_fit", e)
        nb_new = [x for x in nb_new if x not in keep_orders]        # an ordered item is never held back as slow
    # owner 12-05 00:10 "가구는 이제 다루지 말고": no furniture or appliance (non-food listed at depth.no_big_goods.min_list
    # or more) is bought by any path - targets, promises, customer goods orders, window levels. Applied last, so nothing
    # above can add one back; units already on the shelf keep selling.
    ng_ = dp.get("no_big_goods") or {}
    if ng_.get("on"):
        big_goods = {k for k, v in c.cat.items() if (v or (None,) * 5)[3] != "food"
                     and ((v or (None,) * 5)[2] or 0) >= float(ng_.get("min_list", 30000))}
        cut_ = big_goods & set(new)                 # 753 SKUs in the catalog: only the ones that were targets go to no_buy
        for s_ in cut_:
            del new[s_]
        nb_new = sorted(set(nb_new) | cut_ | (big_goods & set(owner_nb)))
        big_skip_ = big_goods
    else:
        big_skip_ = set()
    # owner 12-06 02:30 (observe -> analyse -> decide -> execute, ops/strategy_loop.py): depth.top_lines {sku: units} are
    # trial lines of food the board's top shops sell and we did not carry. They join the targets after every other rule
    # (slow, perishable, tail); the owner's no-buy list still wins. The loop drops a line that does not sell.
    tl_ = {s__: int(q__) for s__, q__ in (dp.get("top_lines") or {}).items()
           if isinstance(q__, (int, float)) and not isinstance(q__, bool) and 0 < q__ <= 6 and s__ in c.cat and s__ not in set(owner_nb)}
    for s__, q__ in tl_.items():
        new[s__] = max(int(new.get(s__, 0)), q__)
    nb_new = [x for x in nb_new if x not in tl_]
    # owner 12-05 ~23:00 "2번 적용해주고" (2 = stop buying the food that does not sell): depth.no_tail_food. A food SKU is
    # in our RANGE when it is among our top_n (50) food sellers of the last `hours` (72) or the market sold it min_mkt24
    # (20)+ times in 24 h; every other food SKU is not bought by any path (applied last, like no_big_goods). 72 h a day:
    # the top 50 made 395 sales and +110k, the other 78 SKUs 20 sales and -55k (expiry 54k; a unit took 15 h to sell
    # at the middle), yet 44 of their units were bought in the last 24 h. The board's top 3 carry 6-25 SKUs.
    # keep_promised: SKUs a customer was promised stay buyable (owner 12-02: a promise must come true) until the handler
    # stops promising SKUs outside the range (agent task); state/carry.json holds the range for it.
    # owner 12-06 12:00 "응 진열이랑 C 비중도 스스로 줄이게 넓혀줘": depth.loop_no_buy {sku: until ts} are the lines the
    # strategy loop rests (ops/strategy_loop.py: lines whose purchases ended as C or expired at a loss, and the slowest
    # lines of the range, a few at a time with a rank guard). A rested line leaves the range (state/carry.json, so the
    # handler does not promise it) and is not bought by any path until the time passes; a line already promised to a
    # customer is still bought (owner 12-02: a promise must come true).
    rest_ = {s__ for s__, t__ in (dp.get("loop_no_buy") or {}).items()
             if isinstance(t__, (int, float)) and not isinstance(t__, bool) and t__ > time.time()}
    nt_ = dp.get("no_tail_food") or {}
    if nt_.get("on"):
        try:
            isfood_ = lambda s__: (c.cat.get(s__) or (None,) * 5)[3] == "food"
            mine_ = Counter()                              # our own record: the ledger shows our sales sealed, 24 h only
            t0_ = c.now - float(nt_.get("hours", 72)) * 3600
            with open(cfg["dir"] / "state" / "sales_private.jsonl", encoding="utf-8") as f_:
                for ln_ in f_:
                    if '"settle"' not in ln_:
                        continue
                    try:
                        r_ = json.loads(ln_)
                    except ValueError:
                        continue
                    if r_.get("kind") != "settle" or (r_.get("ts") or 0) < t0_:
                        continue
                    for raw_ in (r_.get("data") or {}).get("raw") or []:
                        s__ = (raw_.get("data") or {}).get("sku")
                        if s__ and isfood_(s__) and "amount" in (raw_.get("data") or {}):
                            mine_[s__] += 1
            mkt_ = Counter(c.sku(d) for ts, w, d in c.settles if ts >= c.now - 86400 and c.sku(d))
            rng_ = {s__ for s__, _n in mine_.most_common(int(nt_.get("top_n", 50)))} \
                | {s__ for s__, n__ in mkt_.items() if n__ >= int(nt_.get("min_mkt24", 20)) and isfood_(s__)} \
                | {s__ for s__ in (nt_.get("keep") or []) if isinstance(s__, str)} | set(tl_)
            rng_ -= rest_
            prom__ = set()
            if nt_.get("keep_promised", True):
                prom__ = set(((S.read_json(cfg["dir"] / "state" / "promises.json", {}) or {}).get("skus") or {}))
            if len(mine_) >= 20:                           # no sales record (a broken read) must not empty the shelf plan
                tail_ = {s__ for s__ in new if isfood_(s__) and s__ not in rng_ and s__ not in prom__}
                for s__ in tail_:
                    del new[s__]
                nb_new = sorted(set(nb_new) | tail_)
                if not dry:
                    S.write_json_atomic(cfg["dir"] / "state" / "carry.json", {
                        "at": int(time.time()), "skus": sorted(rng_), "cut": sorted(tail_), "promised_kept": sorted(
                            s__ for s__ in new if isfood_(s__) and s__ not in rng_ and s__ in prom__),
                        "rule": f"food in our top {int(nt_.get('top_n', 50))} sellers of {float(nt_.get('hours', 72)):g} h, or "
                                f"{int(nt_.get('min_mkt24', 20))}+ market sales in 24 h"})
        except Exception as e:  # noqa: BLE001
            print("depth no_tail_food", e)
    if rest_:                                              # also when the tail rule is off or could not read the sales
        try:
            prom_r_ = set(((S.read_json(cfg["dir"] / "state" / "promises.json", {}) or {}).get("skus") or {}))
            cut_r_ = {s__ for s__ in rest_ if s__ in new and s__ not in prom_r_}
            for s__ in cut_r_:
                del new[s__]
            nb_new = sorted((set(nb_new) | (rest_ - prom_r_)))
        except Exception as e:  # noqa: BLE001
            print("depth loop_no_buy", e)
    # owner 12-09 11:10 "응 그렇게 바꿔줘" (24 h food only when promised): expiry moves with our rank more than any other number
    # (24-h expired units vs 12-h mean rank r .56, n 16) and food bought under 12 h from grade C expired 21% (53 of 248 in
    # 6 days; 12-24 h 3%, 24 h+ 0.1%). A 24 h line is at most 13 h from C even brand new, and the bar's .80 cap lets it in
    # at 8 h: 18 of the 23 such expiries were 24 h lines (mackerel, tofu, 30 eggs, flatfish, 유부초밥). So a food line that
    # keeps 24 h or less is bought only while a customer is promised it, and no more units than customers waiting.
    # owner 12-09 15:50 "B급인데 C급으로 변하는게 제일 문제야": a goods unit turns C about 96 h after it is bought (cert A;
    # sooner when bought as B) and never expires. Of 152 goods units bought in 9 days, all 135 sold went within 48 h
    # (크리넥스 81/81, mattress 22/23, fridge 21/22, frying pan 6/6); the 15 goods C held are one-off lines that never
    # sold. depth.goods_allow.skus are the only goods lines bought; every other goods SKU leaves the targets.
    ga_ = dp.get("goods_allow") or {}
    if ga_.get("on"):
        try:
            ok_g_ = set(ga_.get("skus") or [])
            cut_g_ = {s__ for s__ in new if (c.cat.get(s__) or (None,) * 5)[3] == "goods" and s__ not in ok_g_}
            for s__ in cut_g_:
                del new[s__]
            nb_new = sorted(set(nb_new) | cut_g_)
        except Exception as e:  # noqa: BLE001
            print("depth goods_allow", e)
    h24_ = dp.get("h24_promised_only") or {}
    if h24_.get("on"):
        try:
            pj_h_ = S.read_json(cfg["dir"] / "state" / "promises.json", {}) or {}
            prom_h_ = (pj_h_.get("skus") or {}) if time.time() - float(pj_h_.get("built_at") or 0) < 3600 else None
            if prom_h_ is not None:                        # a stale promise file must not cut a promised line
                is24_ = lambda s__: (lambda v__: v__[3] == "food" and v__[4] and float(v__[4]) <= 24)(c.cat.get(s__) or (None,) * 5)
                cut_h_ = {s__ for s__ in new if is24_(s__) and int((prom_h_.get(s__) or {}).get("n") or 0) <= 0}
                for s__ in cut_h_:
                    del new[s__]
                cap_h_ = {k: int(v) for k, v in (h24_.get("cap_sku") or {}).items() if not str(k).startswith("_")}
                for s__ in [s__ for s__ in new if is24_(s__)]:
                    new[s__] = max(1, min(int(new[s__]), int((prom_h_.get(s__) or {}).get("n") or 1), cap_h_.get(s__, 99)))
                nb_new = sorted(set(nb_new) | cut_h_)
        except Exception as e:  # noqa: BLE001
            print("depth h24_promised_only", e)
    # 12-13 22:00 owner ("매입을 줄였다가 하나씩 올려보자 ... 상품에 대한 매출 상승률을 봐보자"): experiment. While
    # depth.exp_scale.value < 1, every food target is scaled (round, at least 1) so stock-outs come earlier; the scale
    # steps back up by the hour (scratchpad exp runner) and the experiment ends at 1.0 (key removed).
    try:
        es_ = float(((dp.get("exp_scale") or {}).get("value")) or 1.0)
        if 0 < es_ < 1:
            new = {s_: (max(1, int(round(v_ * es_))) if (c.cat.get(s_) or (None,) * 5)[3] == "food" else v_) for s_, v_ in new.items()}
    except Exception as e:  # noqa: BLE001
        print("depth exp_scale", e)
    # 11-28 14:00: a big-ticket line moves on any change (the owner cut the fridge to 3 at 12:50, the stored target stayed
    # 5 because the change was under 3 units, and restock kept buying 400k fridges)
    if not dry:
        try:
            write_draw_order(cfg, c, new, set(nb_new) | set(owner_nb) | big_skip_)
        except Exception as e:  # noqa: BLE001
            print("depth draw_order", e)
    big_ = {k for k in (((dp.get("flow") or {}).get("big")) or {}) if not str(k).startswith("_")}
    moved = set(new) != set(old) or nb_new != sorted(dp.get("no_buy") or []) or any(abs(new[s] - old.get(s, 0)) >= 3 for s in new) \
        or any(new.get(s, 0) != old.get(s, 0) for s in big_ if s in new or s in old)
    # 12-02 11:45: with at most plan.qty_max (2) a window, a target moves by 1-2 and was never "moved" (3+): the stored
    # targets went 12 minutes without a refresh and a SKU stopped being bought once it reached its stale number. Any change
    # is written now; only the larger moves go to logs/params.jsonl (the whole table is one line).
    small = (not moved) and any(new[s] != old.get(s, 0) for s in new)
    # 12-05: no food unit is bought inside the before-C mark-down window (clear.before_c: under 12 h to grade C a unit is
    # offered at cost, under 6 h at 0.8, under 3 h at 0.5). The B bars of 12-04 (.46-.50, set from hours to sell one unit)
    # let units in that were 2-12 h from C: of 412 food units bought 12-04 13:00 - 12-05 13:00, 41 such units (cost 222k)
    # ended at -56.6k (sold at 0.5-0.9 of cost or expired) while the other 371 earned +106k; a 15 h margin would refuse 13
    # more units that earned +3.7k. So every food line we buy keeps bar >= .45 + fresh_min_h_to_c / shelf hours (at most
    # .80), except the lines in fresh_min_keep (owner 12-03 16:35 "고등어 두부 손해 보고도 사줘"). Bars only go up here.
    bars = False
    try:
        rl_ = params.setdefault("restock_lots", {})
        hh_ = rl_.get("fresh_min_h_to_c")
        if isinstance(hh_, (int, float)) and not isinstance(hh_, bool) and hh_ > 0:
            fm_ = rl_.setdefault("fresh_min", {})
            keep_ = set(rl_.get("fresh_min_keep") or [])
            dflt_ = rl_.get("fresh_min_default")
            dflt_ = float(dflt_) if isinstance(dflt_, (int, float)) and not isinstance(dflt_, bool) else 0.5
            for s_ in new:
                v_ = c.cat.get(s_) or (None,) * 5
                if v_[3] != "food" or not v_[4] or s_ in keep_:
                    continue
                need_ = round(min(0.80, 0.45 + float(hh_) / float(v_[4])), 3)
                cur_ = fm_.get(s_)
                cur_ = float(cur_) if isinstance(cur_, (int, float)) and not isinstance(cur_, bool) else dflt_
                if cur_ < need_ - 1e-9:
                    fm_[s_] = need_
                    bars = True
    except Exception as e:  # noqa: BLE001
        print("depth fresh bars", e)
    if (moved or small or bars) and not dry:
        keep = {k: v for k, v in dp.items() if k not in ("targets", "extra", "no_buy", "no_buy_owner", "slow", "at", "_doc")}
        params["depth"] = {**keep, "targets": new, "extra": extra, "no_buy": nb_new, "no_buy_owner": owner_nb, "slow": slow, "at": int(time.time()),
                           "_doc": "ops/depth.py: hold more of the best sellers than any rival; extra = the owner's fixed small holdings; no_buy = slow lines held back (slow) + the owner's (no_buy_owner); other keys (e.g. extra_paused) are kept"}
        params["version"] = int(params.get("version") or 0) + 1
        tmp = PARAMS.with_name(".params.json.tmp")
        tmp.write_text(json.dumps(params, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(PARAMS)
        if moved:
          with open(cfg["dir"] / "logs" / "params.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"path": "depth.targets", "old": old, "new": new, "role": "depth", "ts": int(time.time()),
                                "why": "best sellers: hold more than the largest rival (x1.1 + 2)"}, ensure_ascii=False) + "\n")
    have = c.shelf_now.get(c.me, {})
    return {"targets": new, "have": {s: have.get(s, 0) for s in new}, "changed": moved}


if __name__ == "__main__":
    import detect
    cfg = S.config()
    c = detect.Ctx(cfg)
    r = update(cfg, c, dry=True)
    for s, t in r["targets"].items():
        print(s, c.name(s), "target", t, "have", r["have"][s])
