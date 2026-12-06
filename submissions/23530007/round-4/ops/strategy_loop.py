#!/usr/bin/env python3
"""Observe -> analyse -> decide -> execute, on a schedule (owner 12-06 02:30: "관측, 분석, 판단, 실행하는 구조로 바꾸자.
주기적으로 상위 유저들 판매 데이터 여러 것들을 관측하고 분석해서 상점의 전략을 판단하고 실행하는거야").

    .venv/bin/python ops/strategy_loop.py            one cycle, nothing written (prints the report)
    .venv/bin/python ops/strategy_loop.py --run      one cycle for real (what ops/watch.py does every strategy.every_h)

No model call: every step is code, so it costs nothing and each decision can be traced to its numbers.

  observe   the board's top food shops (the same list the pricer uses: price.market.top_board) over 24 h / 72 h from the
            public ledger: sales, items, prices by grade, purchases (lot size, cost), expiry, shelf, rank; and ours
            (own record: state/sales_private.jsonl, the ledger's supply/expire rows, inventory, targets).
  analyse   findings with their numbers:
              missing   food the top shops sell (min_units24+ a day in min_shops+ shops) that we neither hold nor buy
              starved   their best sellers that we do buy but had no A/B unit of for `empty`+ of the time
              (a starved line that lost money over 72 h - sales after cost and fees, less expiry - is reported only:
               more of a line that loses is not a decision for code)
              idle      food lines we still buy that no top shop sold in 72 h and we sold at most once
              gaps      shelf size, expiry, purchase cost, lot size, price level against the top shops (numbers only)
  decide    rules with limits (params.strategy):
              missing -> a trial line of `units` (depth.top_lines), at most max_new a cycle and max_lines in all
              starved -> `retry` quotes a window (depth.draw.retry_sku), at most `max` SKUs; back when no longer starved
              a trial line that sold under min_sold in trial_h is dropped and not tried again for 72 h
            Prices follow the top shops through ops/pricer.py (top_board); idle lines through depth.no_tail_food.
            Shelf size, lot size and anything the owner fixed are reported, never changed here.
  execute   ops/params.json (updated_by strategist, logged in logs/params.jsonl), state/strategy_report.md (Korean, for
            the owner), logs/strategy.jsonl (every cycle: observation summary, findings, actions, and the baseline -
            mean rank 24 h, sales and net a day - that the next cycles are judged against).
Never touched: buying grade C, depth.no_buy_owner, forum texts, refunds, budgets.

A/B by rank (owner 12-06 03:00: "판단할때, A/B 테스트해서 순위에 좋은걸로 결정하게 해줘. 매출은 이미 2등이기때문에 약간의
손해는 괜찮아"). The board gives one rank for the whole shop, once an hour, so two settings cannot run side by side:
the shop alternates them in blocks (params.strategy.ab: block_h 3, pattern ABBABAAB then its mirror, so over two days
each arm gets every time of day). ab_step() (ops/watch.py, every pass) switches the arm at a block's start, and after
`days` it compares the hourly ranks of the two arms - the first board snapshot at :40+ KST of each hour, the first
hour of a block left out (the forum price hold and carried-over stock belong to the arm before). The arm with the better
mean rank is kept when the difference is min_diff+ places; closer than that is "no difference" and A (the setting
before the test) stays. B is not adopted when it earns over max_loss_day less a day than A on food sales after cost and
fees. A placebo run on 12-04..12-06 (no real difference) gave 6.12 against 6.00 with block means spread 1.2-1.9, so
min_diff is 1.0 place. One test at a time, from params.strategy.ab.queue: [{"name", "set": {path: [A value, B value]}, "why"}].
Only fast settings can be tested this way (prices, quotes, forum, replies); shelf size and range move over days.
The board's daily mean moves +-1.2 places by itself: a test of two days shows differences of about 1.5+ places only.
"""
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import own_pnl  # noqa: E402
import pricer  # noqa: E402
import status as S  # noqa: E402

PARAMS = OPS / "params.json"
DEF = {"on": True, "execute": True, "every_h": 2,
       "missing": {"min_units24": 12, "min_shops": 2, "max_new": 3, "max_lines": 10, "units": 2, "max_list": 30000,
                   "trial_h": 36, "min_sold": 2, "retry_after_h": 72},
       "starved": {"min_top24": 20, "empty": 0.5, "calm": 0.3, "max": 4, "retry": 3, "max_loss72": 30000},
       "ab": {"on": True, "block_h": 3, "skip_h": 1, "days": 2, "min_diff": 1.0, "max_loss_day": 100000, "queue": []}}
PATTERN = "ABBABAABBAABABBA"                                   # 16 blocks of 3 h = 2 days


def conf(params):
    st = params.get("strategy") or {}
    out = {k: (dict(v, **(st.get(k) or {})) if isinstance(v, dict) else st.get(k, v)) for k, v in DEF.items()}
    return out


def med(x):
    return statistics.median(x) if x else None


def observe(cfg, params, now):
    db = market_db.connect(cfg)
    try:
        cat = market_db.catalog(cfg, db)                       # sku -> (name, leaf, list, kind, shelf hours)
        tb = dict((params.get("price") or {}).get("market", {}).get("top_board") or {}, on=True)
        urls, names = pricer.board_top(cfg, db, now, tb)
        by_name = defaultdict(set)
        for r in db.execute("select data from ledger where kind='join'"):
            d = json.loads(r["data"] or "null") or {}
            if d.get("role") == "shop" and d.get("url") and d.get("name"):
                by_name[d["name"]].add(S.norm_url(d["url"]))
        who = {u: k for k in names for u in by_name[k]}
        me = cfg["name"]
        sold = defaultdict(list)                               # shop -> (ts, sku, grade, share of list)
        buys = defaultdict(list)                               # shop -> (ts, sku, units, cost share of list)
        exp = Counter()                                        # shop -> units expired, 72 h
        for r in db.execute("select ts, kind, data from ledger where kind in ('settle','supply','expire') and round>=4 and ts>=?",
                            (now - 72 * 3600,)):
            d = json.loads(r["data"] or "null") or {}
            sku = d.get("sku") or d.get("item")
            v = cat.get(sku) or (None,) * 5
            if r["kind"] == "settle":
                k = who.get(S.norm_url(d.get("shop")))
                if k and v[3] == "food" and d.get("amount") and v[2] and not market_db.is_probe(d.get("buyer")):
                    sold[k].append((r["ts"], sku, d.get("grade"), int(d["amount"]) / v[2]))
            elif r["kind"] == "supply":
                k = d.get("shop")
                if (k in names or k == me) and v[3] == "food" and v[2] and d.get("units"):
                    buys[k].append((r["ts"], sku, len(d["units"]), (d.get("total") or 0) / len(d["units"]) / v[2]))
            elif d.get("shop") in names or d.get("shop") == me:
                exp[d.get("shop")] += len(d.get("units") or [])
    finally:
        db.close()
    rk, shelf = defaultdict(list), defaultdict(list)
    try:
        with open(cfg["dir"] / "logs" / "board.jsonl", encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if float(r.get("ts") or 0) < now - 86400:
                    continue
                for x in r.get("shops") or []:
                    if isinstance(x.get("rank"), int) and (x.get("name") in names or x.get("name") == me):
                        rk[x["name"]].append(x["rank"])
                        shelf[x["name"]].append(x.get("shelf") or 0)
    except OSError:
        pass
    d = own_pnl.load(cfg)
    isfood = lambda s: (cat.get(s) or (None,) * 5)[3] == "food"
    mine = [(s["t"], s["sku"], s["grade"], s["amt"] / cat[s["sku"]][2]) for s in d["sales"]
            if s["t"] >= now - 72 * 3600 and isfood(s["sku"]) and (cat.get(s["sku"]) or (0, 0, 0))[2]]
    sold[me] = mine

    def shop_row(k):
        s24 = [x for x in sold[k] if x[0] >= now - 86400]
        b72 = buys[k]
        units72 = sum(x[2] for x in b72)
        return {"name": k, "rank24": round(statistics.mean(rk[k]), 1) if rk[k] else None, "shelf": med(shelf[k]),
                "food_sales24": len(s24), "items24": len({x[1] for x in s24}),
                "top_item_share": round(Counter(x[1] for x in s24).most_common(1)[0][1] / len(s24), 2) if s24 else None,
                "price_AB": round(med([x[3] for x in s24 if x[2] in ("A", "B")]) or 0, 3),
                "c_share": round(sum(1 for x in s24 if x[2] == "C") / len(s24), 2) if s24 else None,
                "bought_day": round(units72 / 3, 1), "lot": med([x[2] for x in b72]),
                "cost": round(sum(x[2] * x[3] for x in b72) / units72, 3) if units72 else None,
                "expired_share": round(exp[k] / units72, 3) if units72 else None}
    shops = [shop_row(k) for k in names]
    us = shop_row(me)
    w24 = own_pnl.window(d, now, 24, 0)
    us["net24"] = round(w24["gross"] - w24["fees"] - w24["expiry"] - w24["storage"])     # every line, goods and storage too
    net72 = Counter()                                           # per SKU: after cost and fees, less what expired
    for s in d["sales"]:
        if s["t"] >= now - 72 * 3600:
            net72[s["sku"]] += s["amt"] - s["fee"] - s["cost"]
    for e in d["exps"]:
        if e["t"] >= now - 72 * 3600:
            net72[e["sku"]] -= e["cost"]
    inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    us["shelf_parts"] = dict(Counter(("food " if u.get("kind") == "food" else "goods ") + ("C" if str(u.get("grade") or "")[:1] == "C" else "A/B")
                                     for u in inv))
    us["lines_ab_food"] = len({u.get("sku") for u in inv if u.get("kind") == "food" and str(u.get("grade") or "")[:1] in ("A", "B")})
    held_ab = Counter(u.get("sku") for u in inv if str(u.get("grade") or "")[:1] in ("A", "B"))
    held_c = Counter(u.get("sku") for u in inv if str(u.get("grade") or "")[:1] == "C")
    wf = (S.read_json(cfg["dir"] / "state" / "window_fit.json", {}) or {}).get("rows") or {}
    dp = params.get("depth") or {}
    sku = {}
    for k in names:
        for ts, s, g, p in sold[k]:
            r = sku.setdefault(s, {"u24": 0, "u72": 0, "shops": set(), "A": [], "B": []})
            r["u72"] += 1
            if ts >= now - 86400:
                r["u24"] += 1
                r["shops"].add(k)
                if g in ("A", "B"):
                    r[g].append(p)
    mine24, mine72 = Counter(x[1] for x in mine if x[0] >= now - 86400), Counter(x[1] for x in mine)
    for s in set(sku) | {t for t in (dp.get("targets") or {}) if isfood(t)}:
        r = sku.setdefault(s, {"u24": 0, "u72": 0, "shops": set(), "A": [], "B": []})
        r.update(name=str((cat.get(s) or ("?",))[0])[:26], list=(cat.get(s) or (0, 0, 0))[2], shelf_h=(cat.get(s) or (0,) * 5)[4],
                 shops=sorted(r["shops"]), A=round(med(r["A"]), 3) if r["A"] else None, B=round(med(r["B"]), 3) if r["B"] else None,
                 ours24=mine24[s], ours72=mine72[s], held_ab=held_ab[s], held_c=held_c[s], target=(dp.get("targets") or {}).get(s, 0),
                 no_buy=s in set(dp.get("no_buy") or []), owner_no=s in set(dp.get("no_buy_owner") or []),
                 empty=(wf.get(s) or {}).get("empty_recent"), net72=round(net72[s]))
    return {"at": int(now), "top": names, "shops": shops, "us": us, "sku": sku}


def analyse(ob, cf):
    m, st = cf["missing"], cf["starved"]
    sk = ob["sku"]
    missing = sorted(([s, r] for s, r in sk.items()
                      if r["u24"] >= m["min_units24"] and len(r["shops"]) >= m["min_shops"] and not r["held_ab"] and not r["ours24"]
                      and (not r["target"] or r["no_buy"]) and not r["owner_no"] and 0 < (r["list"] or 0) < m["max_list"]),
                     key=lambda x: -x[1]["u24"])
    starved = sorted(([s, r] for s, r in sk.items()
                      if r["target"] and not r["no_buy"] and r["u24"] >= st["min_top24"] and (r["empty"] or 0) >= st["empty"]),
                     key=lambda x: -x[1]["u24"])
    idle = sorted(([s, r] for s, r in sk.items() if r["target"] and not r["no_buy"] and not r["u72"] and r["ours72"] <= 1),
                  key=lambda x: x[1]["name"])
    tops = ob["shops"]
    mid = lambda k: med([x[k] for x in tops if x.get(k) is not None])
    gaps = {k: {"top": mid(k), "ours": ob["us"].get(k)} for k in
            ("rank24", "shelf", "food_sales24", "items24", "price_AB", "c_share", "bought_day", "lot", "cost", "expired_share")}
    return {"missing": missing, "starved": starved, "idle": idle, "gaps": gaps}


def decide(an, params, state, cf, now):
    """Actions as {"path", "value" | "__del__", "why"} plus the new loop state; nothing is written here."""
    m, st = cf["missing"], cf["starved"]
    dp = params.get("depth") or {}
    acts, notes = [], []
    lines = dict(dp.get("top_lines") or {})
    trial = dict(state.get("lines") or {})                       # sku -> {"at", "name"}
    dropped = dict(state.get("dropped") or {})                   # sku -> ts
    sk = dict(an["_sku"])
    for s in list(lines):                                        # judge the trial lines first
        t0 = float((trial.get(s) or {}).get("at") or 0)
        if t0 and now - t0 >= m["trial_h"] * 3600 and (sk.get(s) or {}).get("ours72", 0) < m["min_sold"]:
            acts.append({"path": f"depth.top_lines.{s}", "__del__": True,
                         "why": f"trial line {(trial.get(s) or {}).get('name')}: sold {(sk.get(s) or {}).get('ours72', 0)} in "
                                f"{(now - t0) / 3600:.0f} h (under {m['min_sold']}): dropped, not tried again for {m['retry_after_h']} h"})
            lines.pop(s)
            trial.pop(s, None)
            dropped[s] = int(now)
    new = 0
    for s, r in an["missing"]:
        if new >= m["max_new"] or len(lines) >= m["max_lines"]:
            break
        if s in lines or now - float(dropped.get(s) or 0) < m["retry_after_h"] * 3600:
            continue
        acts.append({"path": f"depth.top_lines.{s}", "value": int(m["units"]),
                     "why": f"top shops sold {r['name']} {r['u24']} times in 24 h in {len(r['shops'])} shops "
                            f"({', '.join(r['shops'][:3])}; B {r['B']}, A {r['A']} of list); we hold and buy none: trial line of {m['units']}"})
        lines[s] = int(m["units"])
        trial[s] = {"at": int(now), "name": r["name"]}
        new += 1
    retry = dict(((dp.get("draw") or {}).get("retry_sku")) or {})
    auto = dict(state.get("retry") or {})                        # sku -> the value before the loop raised it (None = no row)
    ok_loss = -float(st.get("max_loss72", 0))                   # owner 12-06 03:00: a small loss is fine (cash is 2nd)
    want = [s for s, r in an["starved"] if r.get("net72", 0) >= ok_loss][: int(st["max"])]
    for s, r in an["starved"]:
        if r.get("net72", 0) < ok_loss:
            notes.append(f"{r['name']}: 상위 가게 {r['u24']}개/일, 우리는 품절 {r['empty']:.0%}인데 72시간 손익 {r['net72']:,}원 (손해가 한도를 넘어 견적을 늘리지 않음)")
    for s in list(auto):                                         # no longer starved: as it was
        e = (sk.get(s) or {}).get("empty")
        if s not in want and (e is None or e < st["calm"]):
            old = auto.pop(s)
            acts.append({"path": f"depth.draw.retry_sku.{s}", **({"value": old} if old is not None else {"__del__": True}),
                         "why": f"{(sk.get(s) or {}).get('name')}: out of A/B {e} of the time now (under {st['calm']}): quotes back to {old}"})
    for s in want:
        cur = retry.get(s)
        if isinstance(cur, (int, float)) and cur >= st["retry"]:
            continue
        r = sk[s]
        auto.setdefault(s, cur if isinstance(cur, (int, float)) else None)
        acts.append({"path": f"depth.draw.retry_sku.{s}", "value": int(st["retry"]),
                     "why": f"{r['name']}: top shops sold {r['u24']} in 24 h, we had no A/B unit {r['empty']:.0%} of the time "
                            f"(we sold {r['ours24']}): {st['retry']} quotes a window (was {cur})"})
    g = an["gaps"]
    if g["shelf"]["top"] and g["shelf"]["ours"] and g["shelf"]["ours"] > 3 * g["shelf"]["top"]:
        sp_ = an.get("_us", {}).get("shelf_parts") or {}
        notes.append(f"진열: 우리 {g['shelf']['ours']:.0f}개 (A·B 식품 {sp_.get('food A/B', 0)}개 {an.get('_us', {}).get('lines_ab_food')}품목, "
                     f"C 식품 {sp_.get('food C', 0)}개, 가구·잡화 {sp_.get('goods A/B', 0) + sp_.get('goods C', 0)}개), 상위 가게 중간 {g['shelf']['top']:.0f}개")
    if g["lot"]["top"] and g["lot"]["ours"] and g["lot"]["top"] > g["lot"]["ours"]:
        notes.append(f"한 번 매입 수량: 우리 {g['lot']['ours']}개, 상위 가게 중간 {g['lot']['top']}개")
    return acts, notes, {"lines": trial, "dropped": dropped, "retry": auto}


def apply(cfg, acts, role="strategist"):
    if not acts:
        return
    params = json.loads(PARAMS.read_text(encoding="utf-8"))
    rows = []
    for a in acts:
        keys = a["path"].split(".")
        o = params
        for k in keys[:-1]:
            o = o.setdefault(k, {})
        old = o.get(keys[-1])
        if a.get("__del__"):
            o.pop(keys[-1], None)
            new = None
        else:
            o[keys[-1]] = new = a["value"]
        rows.append({"path": a["path"], "old": old, "new": new, "why": a["why"], "role": role, "ts": int(time.time())})
    params["version"] = int(params.get("version") or 0) + 1
    params["updated"], params["updated_by"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), role
    tmp = PARAMS.with_name(".params.json.tmp")
    tmp.write_text(json.dumps(params, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(PARAMS)
    with open(cfg["dir"] / "logs" / "params.jsonl", "a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def hourly_ranks(cfg, t0, t1):
    """[(time of the board update, rank)] for each KST hour in [t0, t1): the first snapshot at :40 or later; the update
    itself came at about :20 of that hour."""
    seen, out = set(), []
    try:
        with open(cfg["dir"] / "logs" / "board.jsonl", encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                ts = float(r.get("ts") or 0)
                if ts < t0 or ts >= t1 + 3600:
                    continue
                k = time.gmtime(ts + 9 * 3600)
                hour = (k.tm_yday, k.tm_hour)
                if k.tm_min < 40 or hour in seen:
                    continue
                rk = next((x.get("rank") for x in r.get("shops") or [] if x.get("name") == cfg["name"]), None)
                if isinstance(rk, int):
                    seen.add(hour)
                    out.append((ts - (k.tm_min - 20) * 60 - k.tm_sec, rk))
    except OSError:
        pass
    return [x for x in out if t0 <= x[0] < t1]


def ab_numbers(cfg, t, cf, now):
    """Per arm: hourly ranks (first skip_h of each block left out), block means, sales after cost and fees per hour."""
    bh, skip = float(cf["block_h"]) * 3600, float(cf["skip_h"]) * 3600
    arm_at = lambda ts: PATTERN[int((ts - t["start"]) // bh) % len(PATTERN)]
    end = min(now, t["start"] + float(cf["days"]) * 86400)
    out = {"A": {"ranks": [], "blocks": defaultdict(list), "gain": 0.0, "hours": 0.0},
           "B": {"ranks": [], "blocks": defaultdict(list), "gain": 0.0, "hours": 0.0}}
    for ts, rk in hourly_ranks(cfg, t["start"], end):
        if (ts - t["start"]) % bh >= skip:
            a = out[arm_at(ts)]
            a["ranks"].append(rk)
            a["blocks"][int((ts - t["start"]) // bh)].append(rk)
    d = own_pnl.load(cfg)
    for x in d["sales"]:                                        # food only: one fridge sold in a block would decide it
        if t["start"] <= x["t"] < end and (d["cat"].get(x["sku"]) or (0, 0, ""))[2] == "food":
            out[arm_at(x["t"])]["gain"] += x["amt"] - x["fee"] - x["cost"]
    for i in range(int((end - t["start"]) // bh) + 1):
        b0 = t["start"] + i * bh
        out[PATTERN[i % len(PATTERN)]]["hours"] += max(0.0, min(end, b0 + bh) - b0) / 3600
    res = {}
    for k, a in out.items():
        bm = [statistics.mean(v) for v in a["blocks"].values()]
        res[k] = {"n": len(a["ranks"]), "rank": round(statistics.mean(a["ranks"]), 2) if a["ranks"] else None, "blocks": len(bm),
                  "sd_blocks": round(statistics.stdev(bm), 2) if len(bm) > 1 else None,
                  "gain_day": round(a["gain"] / a["hours"] * 24) if a["hours"] else None}
    return res


def ab_step(cfg, now=None):
    """Start, switch or finish the rank A/B test. Cheap; called on every watch pass. Returns a short note or None."""
    now = now or time.time()
    params = json.loads(PARAMS.read_text(encoding="utf-8"))
    cf = conf(params)["ab"]
    sp = cfg["dir"] / "state" / "strategy_state.json"
    state = S.read_json(sp, {}) or {}
    t = state.get("ab")
    if not cf.get("on") or not conf(params)["execute"]:
        return None
    get = lambda path: _dig(params, path)
    if not t:
        q = [x for x in (cf.get("queue") or []) if isinstance(x, dict) and x.get("name") and isinstance(x.get("set"), dict)
             and x["name"] not in {d.get("name") for d in state.get("ab_done") or []}]
        if not q:
            return None
        k = time.gmtime(now + 9 * 3600)                         # blocks begin at :25 KST, right after the board's update
        start = now - (k.tm_min * 60 + k.tm_sec) + 25 * 60 + (3600 if k.tm_min >= 25 else 0)
        t = {"name": q[0]["name"], "set": q[0]["set"], "why": q[0].get("why", ""), "start": int(start), "arm": None,
             "before": {p_: get(p_) for p_ in q[0]["set"]}}
        state["ab"] = t
        S.write_json_atomic(sp, state)
        return f"A/B {t['name']}: starts {time.strftime('%m-%d %H:%M', time.gmtime(start + 9 * 3600))} KST"
    if now < t["start"]:
        return None
    if now >= t["start"] + float(cf["days"]) * 86400:           # judge
        r = ab_numbers(cfg, t, cf, now)
        a, b = r["A"], r["B"]
        win, why = "A", "no ranks recorded"
        if a["rank"] is not None and b["rank"] is not None:
            diff = a["rank"] - b["rank"]                        # > 0: B ranks better
            loss = (a["gain_day"] or 0) - (b["gain_day"] or 0)
            if diff >= float(cf["min_diff"]) and loss <= float(cf["max_loss_day"]):
                win, why = "B", f"B ranks {diff:.2f} places better"
            elif diff >= float(cf["min_diff"]):
                why = f"B ranks {diff:.2f} better but earns {loss:,.0f} less a day (limit {cf['max_loss_day']:,})"
            elif diff <= -float(cf["min_diff"]):
                why = f"A ranks {-diff:.2f} places better"
            else:
                why = f"no difference ({diff:+.2f} places, under {cf['min_diff']}): the setting before the test stays"
        acts = [{"path": p_, "value": v_[0 if win == "A" else 1],
                 "why": f"A/B by rank '{t['name']}' ended: {why}. A {a['rank']} (n {a['n']}, {a['gain_day']}/day), "
                        f"B {b['rank']} (n {b['n']}, {b['gain_day']}/day)"} for p_, v_ in t["set"].items()]
        apply(cfg, acts, role="experiment")
        done = dict(t, ended=int(now), winner=win, why=why, numbers=r)
        state["ab_done"] = (state.get("ab_done") or []) + [done]
        state.pop("ab", None)
        S.write_json_atomic(sp, state)
        with open(cfg["dir"] / "logs" / "strategy.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": int(now), "ab_result": done}, ensure_ascii=False) + "\n")
        return f"A/B {t['name']}: {win} kept - {why}"
    arm = PATTERN[int((now - t["start"]) // (float(cf["block_h"]) * 3600)) % len(PATTERN)]
    if arm != t.get("arm"):
        blk = int((now - t["start"]) // (float(cf["block_h"]) * 3600))
        apply(cfg, [{"path": p_, "value": v_[0 if arm == "A" else 1],
                     "why": f"A/B by rank '{t['name']}': block {blk + 1} of {int(float(cf['days']) * 24 / float(cf['block_h']))}, arm {arm}"}
                    for p_, v_ in t["set"].items() if get(p_) != v_[0 if arm == "A" else 1]], role="experiment")
        t["arm"] = arm
        state["ab"] = t
        S.write_json_atomic(sp, state)
        return f"A/B {t['name']}: arm {arm}"
    return None


def _dig(d, path):
    for k in path.split("."):
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


def report(ob, an, acts, notes, executed):
    kst = time.strftime("%m-%d %H:%M", time.gmtime(ob["at"] + 9 * 3600))
    L = [f"# 전략 순환 {kst} KST", "", "## 관측: 상위 식품 가게와 우리 (최근 24시간, 매입·폐기는 72시간)", "",
         "| 가게 | 평균 순위 | 진열 | 식품 판매 | 품목 수 | 1위 품목 비중 | A·B 판매가(정가 대비) | C 비중 | 매입/일 | 한 번 매입 | 매입가 | 폐기 비율 |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    f = lambda v, p="": "-" if v is None else (f"{v:.0%}" if p == "%" else f"{v:g}")
    for x in ob["shops"] + [dict(ob["us"], name="yms979 (우리)")]:
        L.append(f"| {x['name']} | {f(x['rank24'])} | {f(x['shelf'])} | {x['food_sales24']} | {x['items24']} | {f(x['top_item_share'], '%')} | "
                 f"{f(x['price_AB'])} | {f(x['c_share'], '%')} | {f(x['bought_day'])} | {f(x['lot'])} | {f(x['cost'])} | {f(x['expired_share'], '%')} |")
    L += ["", f"우리 24시간 손익(가구·보관료 포함): {ob['us'].get('net24'):,}원", "", "## 분석", ""]
    L.append(f"- 상위 가게가 팔고 우리는 없는 식품: {len(an['missing'])}개" + ("" if not an["missing"] else " — " + ", ".join(
        f"{r['name']} ({r['u24']}개/일, {len(r['shops'])}곳)" for s, r in an["missing"][:6])))
    L.append(f"- 상위 가게 주력인데 우리가 자주 품절인 식품: {len(an['starved'])}개" + ("" if not an["starved"] else " — " + ", ".join(
        f"{r['name']} (품절 {r['empty']:.0%}, 상위 {r['u24']}개/일, 우리 {r['ours24']}개)" for s, r in an["starved"][:6])))
    L.append(f"- 상위 가게는 72시간 동안 안 팔았고 우리도 1개 이하로 판 매입 품목: {len(an['idle'])}개" + ("" if not an["idle"] else " — " + ", ".join(
        r["name"] for s, r in an["idle"][:8])))
    L += ["", f"## 판단과 실행 ({'적용함' if executed else '적용 안 함: 모의 실행'})", ""]
    L += [f"- {a['path']} → {'삭제' if a.get('__del__') else a['value']}: {a['why']}" for a in acts] or ["- 바꿀 것 없음"]
    L += ["", "## 사장님 판단이 필요한 차이", ""] + ([f"- {n}" for n in notes] or ["- 없음"])
    return "\n".join(L) + "\n"


def ab_report(cfg, now):
    params = json.loads(PARAMS.read_text(encoding="utf-8"))
    cf = conf(params)["ab"]
    state = S.read_json(cfg["dir"] / "state" / "strategy_state.json", {}) or {}
    L = ["", "## 순위 A/B 시험", ""]
    t = state.get("ab")
    kst = lambda ts: time.strftime("%m-%d %H:%M", time.gmtime(ts + 9 * 3600))
    if t:
        L.append(f"- 진행 중: {t['name']} ({kst(t['start'])} ~ {kst(t['start'] + float(cf['days']) * 86400)} KST, 지금 {t.get('arm') or '시작 전'})")
        for p_, v_ in t["set"].items():
            L.append(f"  - {p_}: A = {v_[0]}, B = {v_[1]}")
        if now > t["start"]:
            r = ab_numbers(cfg, t, cf, now)
            for k in "AB":
                L.append(f"  - {k}: 평균 순위 {r[k]['rank']} (시간별 {r[k]['n']}개, 구간 {r[k]['blocks']}개), 판매 이익 하루 {r[k]['gain_day']}원")
    else:
        L.append("- 진행 중인 시험 없음")
    for d in (state.get("ab_done") or [])[-3:]:
        L.append(f"- 끝남 {kst(d['ended'])}: {d['name']} → {d['winner']} 유지 ({d['why']})")
    q = [x.get("name") for x in cf.get("queue") or [] if x.get("name") not in {d.get("name") for d in state.get("ab_done") or []}
         and x.get("name") != (t or {}).get("name")]
    L.append(f"- 대기: {', '.join(q) if q else '없음'}")
    return "\n".join(L) + "\n"


def cycle(cfg, run=False, now=None):
    now = now or time.time()
    params = json.loads(PARAMS.read_text(encoding="utf-8"))
    cf = conf(params)
    sp = cfg["dir"] / "state" / "strategy_state.json"
    state = S.read_json(sp, {}) or {}
    ob = observe(cfg, params, now)
    an = analyse(ob, cf)
    an["_sku"], an["_us"] = ob["sku"], ob["us"]
    acts, notes, new_state = decide(an, params, state, cf, now)
    do = bool(run and cf["on"] and cf["execute"] and acts)
    if do:
        apply(cfg, acts)
    text = report(ob, an, acts, notes, do or (run and not acts)) + ab_report(cfg, now)
    if run:
        out_ = dict(new_state if do or not acts else state, at=int(now))
        keep_ = S.read_json(sp, {}) or {}               # 12-06 11:30: decide() returns only its own keys, so every cycle
        for k_ in ("ab", "ab_done"):                    # wiped the running rank test and ab_step started it again at the
            if k_ in keep_:                             # next :25 (02:25, 04:25, ... 10:25: arm A all night, B never ran)
                out_[k_] = keep_[k_]
        S.write_json_atomic(sp, out_)
        (cfg["dir"] / "state" / "strategy_report.md").write_text(text, encoding="utf-8")
        with open(cfg["dir"] / "logs" / "strategy.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": int(now), "top": ob["top"], "shops": ob["shops"], "us": ob["us"], "gaps": an["gaps"],
                                "missing": [[s, r["name"], r["u24"], len(r["shops"])] for s, r in an["missing"][:15]],
                                "starved": [[s, r["name"], r["u24"], r["empty"], r["ours24"]] for s, r in an["starved"][:15]],
                                "idle": [s for s, r in an["idle"]], "actions": acts, "notes": notes, "executed": do,
                                "baseline": {"rank24": ob["us"]["rank24"], "food_sales24": ob["us"]["food_sales24"],
                                             "net24": ob["us"].get("net24")}}, ensure_ascii=False) + "\n")
    return {"report": text, "actions": acts, "executed": do}


if __name__ == "__main__":
    print(cycle(S.config(), run="--run" in sys.argv)["report"])
