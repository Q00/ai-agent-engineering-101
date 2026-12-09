# restock_batch: buys food the market sells, but never more than the shop can sell. The limits are in code, not in a prompt:
# a SKU already in stock is skipped (breadth, not depth), total stock stays under MAX_UNITS, 1 unit each above 40 units, unit cost <= 0.65 of list, 10% of balance per lot,
# cash floor from playbook/safety.json, one quote per 10 s, 150 s budget, 429 (window closed) returns at once.
import json, pathlib, time, httpx
# MAX_UNITS 150 until 11-27 08:10: 19 h of selling lost 7.6만 (expiry 6.7만 > gross 4.0만)
# 11-27 09:00 user: fewer units per item, more items. MAX_NEW 8 -> 12 kinds a window, at most PER_SKU units of a kind
MAX_UNITS, SOFT, CORE, MAX_NEW, REC = 90, 70, 20, 12, "state/restock_batch.json"   # 11-30 23:00 user: at most 90 units;   # 90 until 11-28 21:50 (user: balance best sellers and one of each other kind; above 90 allowed)
NEW_CAP = 85
PER_SKU, CEILING = 6, 95   # 11-30 23:35 user: the kept best sellers are refilled even at the 90 cap, up to 95; 110 until 11-30 23:00 (user: hard cap 90, no over-cap refills);   # 2 until 11-27 17:25 (tofu), 3 until 11-28 04:00 (eggs)

def run(args, kit):
    sim = args.get("_sim") if kit.testing else None
    h = {"authorization": "Bearer " + kit.token("shop")}
    def post(body):
        if sim: return (sim["quotes"].pop(0) if sim["quotes"] else (429, {"wait": 1})) if "sku" in body else (200, {"units": ["u"]})
        r = httpx.post(kit.market + "/api/supply", headers=h, json=body, timeout=25)
        try: return r.status_code, r.json()
        except Exception: return r.status_code, {"text": r.text[:200]}
    # 12-09 13:00 user (wind-down phase 1): caps from playbook/r4_candidates.json when set (new_cap 55, ceiling 60)
    try: cj0 = (sim.get("caps") or {}) if sim else json.loads(pathlib.Path("playbook/r4_candidates.json").read_text(encoding="utf-8"))
    except Exception: cj0 = {}
    NEW_CAP, CEILING = int(cj0.get("new_cap") or 85), int(cj0.get("ceiling") or 95)
    inv = sim["inventory"] if sim else httpx.get(kit.market + "/api/inventory", headers=h, timeout=20).json()
    units, bal = inv.get("units", []), int(inv.get("balance") or 0)
    have = {}
    for u in units: have[u["sku"]] = have.get(u["sku"], 0) + 1
    # a time-boxed push (11-28 08:40 user: sell as much as possible while the repeat-5% event runs): higher cap, +1 a kind
    try: bst = (sim or {}).get("boost") if sim else json.loads(pathlib.Path("playbook/r4_candidates.json").read_text(encoding="utf-8")).get("boost") or {}
    except Exception: bst = {}
    bst = bst or {}
    on = time.time() < float(bst.get("until", 0)) or bool(bst.get("force"))
    cap = int(bst.get("max_units", MAX_UNITS)) if on else MAX_UNITS
    if not on and len(units) >= CEILING: return {"ok": True, "bought": [], "why": f"stock {len(units)} units >= {CEILING}: sell first"}   # 12-09: the ceiling holds under the cap too
    bonus = int(bst.get("bonus", 1)) if on else 0
    room = cap - len(units)
    # 11-27 09:35: over the cap, dead stock (45 of 56 kinds unsold in 24 h) blocked the refill of the best sellers
    # (eggs, tofu, mackerel, 쌈채소, apples: 9-13 sold a day each, 0 in stock). Over the cap, sold-out best sellers
    # still get one unit each, up to 6 a window, never past CEILING units.
    over = room <= 0
    if over:
        if len(units) >= CEILING: return {"ok": True, "bought": [], "why": f"stock {len(units)} units >= {CEILING}: sell first"}
        room = min(4, CEILING - len(units))
    # 12-02 04:44: just under the cap (86 units) the 4 free places went to the first kept kinds every window; 실큰두부
    # (kept at 3, market 50 a day) was not bought in 3 windows and 5 tofu asks found none. The user's rule (11-30 23:35)
    # is that kept kinds are refilled up to CEILING; that holds under the cap as well as over it.
    keep_room = room if over else CEILING - len(units)
    # 12-02 17:14: at 93-95 units the kept kinds had 0-2 places a window; 실큰두부 (keep 3) and 두유 (keep 2) were out for
    # hours and 6 tofu/soy asks in an hour found none, while ~60 one-unit kinds that sell slowly held the rest. New kinds
    # stop at NEW_CAP so the best sellers always have room (total still under CEILING, the user's 90-95 level).
    if not over and not on: room = min(room, NEW_CAP - len(units))
    s = json.loads(pathlib.Path("playbook/safety.json").read_text(encoding="utf-8"))
    floor = max(s["cash_floor_min"], int(s["cash_floor_ratio"] * (s.get("start_credits") or bal)))
    cj = {} if args.get("candidates") else json.loads(pathlib.Path("playbook/r4_candidates.json").read_text(encoding="utf-8"))
    # 12-09 13:00 user (round ends 12-14 23:59): phase 2 (12-13 00:00) buys only short-shelf kinds (<= 96 h), phase 3
    # (12-14 00:00) buys nothing; stock left at the end is not cash
    wd = args.get("wind_down") if args.get("wind_down") is not None else cj.get("wind_down") or {}
    nowt = float(args.get("_now") or time.time()) if kit.testing else time.time()
    if wd and nowt >= float(wd.get("phase3", 9e18)): return {"ok": True, "bought": [], "why": "wind-down phase 3: no restock before the round ends"}
    ph2 = bool(wd) and nowt >= float(wd.get("phase2", 9e18))
    base = args.get("candidates") or cj["candidates"]
    prem = [] if args.get("candidates") else cj.get("premium", [])
    fresh = [c["sku"] for c in base if (c.get("shelf_hours") or 999) <= 48][:5]     # keep only the 5 best-selling fresh goods
    cands = base[:10] + prem + base[10:] + ([] if args.get("candidates") else cj.get("extra", []))
    cands = [c for c in cands if (c.get("shelf_hours") or 999) > 48 or c["sku"] in fresh or c in prem]
    keep = {} if args.get("candidates") else cj.get("keep", {})
    if args.get("keep"): keep = args["keep"]
    own = {k: int(v) for k, v in keep.items()}   # the kept kinds the person and I chose (the market top list is added to keep later)
    first = [c for c in base if c["sku"] in keep]                            # the best sellers are topped up first
    cands = first + [c for c in cands if c["sku"] not in keep]
    core = {c["sku"] for c in base[:CORE]} | {c["sku"] for c in prem} | set(keep)
    if len(units) >= int(cj.get("soft_cap", SOFT)):                    # money in stock is not score: above 80 units only refill the 20 best sellers
        # 11-27 09:00 user: more kinds, fewer units. Above the soft cap a kind we do not stock yet may still come in,
        # one unit, if it keeps a week or more (no expiry risk)
        cands = [c for c in cands if c["sku"] in core or (not have.get(c["sku"]) and (c.get("shelf_hours") or 999) >= 168)]
    import re
    big = lambda c: bool(re.search(r"(\d{2,}\s*(개입|개|봉|입|알|구|팩|병|T))|박스|[3-9]\s*kg|\d{2,}\s*kg|대용량|업소용", c.get("name", "")))
    cands = sorted(cands, key=lambda c: (big(c), cands.index(c)))           # small packs first: customers refuse 6-32 piece packs
    sold12 = sim.get("sold12", {}) if sim else {}
    mkt3 = dict(sim.get("mkt3", {})) if sim else {}      # what the whole market sold in the last 3 h
    if not sim and not args.get("candidates"):
        try:
            top = httpx.get(kit.market + "/api/ledger", params={"after": -1}, timeout=15).json()[-1]["seq"]
            a, mine, now0 = max(0, top - 3000), set(), time.time()
            while True:
                rows = httpx.get(kit.market + "/api/ledger", params={"after": a}, timeout=30).json()
                if not rows: break
                for e in rows:
                    d = e.get("data") or {}
                    if e["kind"] == "join" and d.get("name") == kit.name: mine.add(d.get("url"))
                    if e["kind"] == "settle" and (d.get("shop") in mine or d.get("shop") == kit.shop_url) and e["ts"] > now0 - 12 * 3600:
                        sold12[d.get("sku")] = sold12.get(d.get("sku"), 0) + 1
                    if e["kind"] == "settle" and d.get("sku") and e["ts"] > now0 - 3 * 3600:
                        mkt3[d["sku"]] = mkt3.get(d["sku"], 0) + 1
                a = rows[-1]["seq"]
                if len(rows) < 500: break
        except Exception: pass
    # 11-26 13:50 user: buy what the market sells most right now (top 15 foods of the last 3 h), A/B only
    if mkt3:
        try:
            catl = sim.get("catalog") if sim else {c["sku"]: c for c in httpx.get(kit.market + "/api/catalog", timeout=30).json()}
            topm = [s for s, _ in sorted(mkt3.items(), key=lambda kv: -kv[1]) if s in catl and catl[s].get("kind") == "food" and (catl[s].get("shelf_hours") or 999) >= 48][:30]   # 15 until 11-30 23:45 (user: fill the room freed by the 3-unit limit with the next best sellers, as many kinds as possible)   # 24 h shelf items expired unsold (11-26 21:55)
            known = {c["sku"] for c in cands}
            newc = [{"sku": s, "name": catl[s]["name"], "list_price": catl[s]["list_price"], "shelf_hours": catl[s].get("shelf_hours")}
                    for s in topm if s not in known]
            for s in topm: keep.setdefault(s, 1); core.add(s)
            byk = {c["sku"]: c for c in cands + newc}
            cands = [byk[s] for s in topm] + [c for c in cands if c["sku"] not in topm]
        except Exception: pass
    first = [s for s in (cj.get("first") or []) if s in keep]   # the person's one-off tests go before the market list (11-26 16:55)
    if first: cands = [c for c in cands if c["sku"] in first] + [c for c in cands if c["sku"] not in first]
    # 12-02 17:44: the 30 market best sellers went before our own kept kinds; 실큰두부 and 두유 (keep 3 and 2, sold out)
    # were not reached in 5 windows. Our kept kinds of 2+ come first: sold-out ones, then the fastest sellers.
    pri = sorted([c for c in cands if own.get(c["sku"], 0) >= 2], key=lambda c: (have.get(c["sku"], 0) > 0, -sold12.get(c["sku"], 0)))
    cands = pri + [c for c in cands if own.get(c["sku"], 0) < 2]
    if over:   # only sold-out kinds we sold in the last 12 h, one each
        # 10:25: eggs (13 a day) sold out again between windows with one unit: a kind sold 4+ in 12 h keeps 2
        # 17:25: tofu (8+ in 12 h) was on someone's checkout whenever the next customer asked: 3 of those
        # 11-28 04:00: eggs and 그릭요거트 sold out between windows at 44 checkouts in 30 min: 12+ in 12 h keeps 5
        want = {c["sku"]: (3 if sold12.get(c["sku"], 0) >= 8 else 2 if sold12.get(c["sku"], 0) >= 4 else 1) for c in cands if sold12.get(c["sku"], 0) > 0}
        for s in cj.get("a_only", []):   # 11-28 14:45: the one-off vacuum test is bought even over the cap (it had no sales yet, so it never qualified)
            if s in keep and not have.get(s): want[s] = 1
        for s in cj.get("low_margin", []):   # 11-27 19:35 user: kinds that earn little get one unit
            if s in want: want[s] = 1
        hi = cj.get("first", [])             # the best earners first
        # 11-28 16:00 user wants stock at 90: over the cap only sold-out kinds, at most 2 each (stock went 112 -> 121 in 30 min)
        want = {s: min(n, 2) for s, n in want.items()}
        # 11-30 23:35 user: the kinds kept at 2+ (keep list) are remembered and topped back to their count as soon as one
        # sells, even over the cap (up to CEILING); other kinds only when sold out
        for s, n in keep.items():
            mk = int(cj.get("max_per_kind") or 3)   # 12-09 23:30 user: best sellers up to 5 (3 since 11-30)
            if int(n) >= 2 and have.get(s, 0) < min(int(n), mk): want[s] = min(int(n), mk)
        cands = sorted([c for c in cands if c["sku"] in want and have.get(c["sku"], 0) < want[c["sku"]]], key=lambda c: 0 if c["sku"] in hi else 1)
        keep = {s: n + (bonus if n >= 2 else 0) for s, n in want.items()}
    # 12-10 01:20: the best sellers with a long shelf (둥굴레차, 코나커피, 크리넥스) are not wind-down stock: kept at 2+ or listed
    if ph2: cands = [c for c in cands if (c.get("shelf_hours") or 999) <= 96 or c["sku"] in (wd.get("exempt") or [])]
    p = pathlib.Path("state/restock_test.json" if kit.testing else REC)
    rec = json.loads(p.read_text()) if p.exists() else []
    out, t0, last, waited = [], time.monotonic(), 0.0, False
    for c in cands:
        if len([o for o in out if o["status"] == "bought"]) >= MAX_NEW or (room <= 0 and keep_room <= 0): break
        r_here = keep_room if c["sku"] in own else room   # market top-list kinds use the new-kind room (85)
        if r_here <= 0: continue
        if time.monotonic() - t0 > 150: out.append({"status": "budget", "why": "150 s used: rest next window"}); break
        sku = c["sku"]
        # 11-28 10:55: under the cap the keep target (2) ignored demand; eggs (12+ in 12 h) were out and two customers posted
        # that no 20-egg unit could be paid. The 12 h sales tier applies here too.
        s12 = sold12.get(sku, 0); tier = 3 if s12 >= 8 else 2 if s12 >= 4 else 1   # 11-30 23:35 user: at most 3 of a kind (5 before)
        base_t = max(int(keep.get(sku, 1)), tier if sku in keep else 0)
        tgt = min(base_t + (bonus if sku in keep and not over else 0), PER_SKU + bonus, 1 if sku in cj.get("low_margin", []) else PER_SKU + bonus)
        if have.get(sku, 0) >= tgt: continue
        if sku in keep and (c.get("shelf_hours") or 999) <= 96:
            tgt = min(tgt, have.get(sku, 0) + 2)   # perishables: at most 2 a lot, fresher units
            # no more than we sold in the last 12 h (at least 1): 13 units expired, eggs were kept at 5 while we sold 1 in 12 h
            # 12-02 18:14: a kept best seller (2+) that sold out has no sales in 12 h exactly because it is out; 실큰두부 and 두유
            # were never bought again for 3 h. One unit comes back for those, so they can sell (and earn their target) again.
            tgt = min(tgt, max(sold12.get(sku, 0), 1 if (own.get(sku, 0) >= 2 and not have.get(sku) and (mkt3.get(sku, 0) >= 1 or sku in (cj.get("comeback") or args.get("comeback") or []))) else 0))   # 12-02 19:14: tofu sold 1 in the whole market since 12:43 but 6 asked us an hour: playbook comeback list   # and the market still sells it (1+ in 3 h; 12-02 18:50 tofu had 1 while 6 asked us in an hour)   # no sale in 12 h, no refill (11-27 08:10: the minimum of 1 fed 14 expiries in 19 h)
            if have.get(sku, 0) >= tgt: continue
        qty = min(tgt - have.get(sku, 0) if sku in keep else 1, r_here)   # one of each new kind (11-27 09:00)
        if not sim: time.sleep(max(0.0, 10.5 - (time.monotonic() - last)))
        last = time.monotonic()
        st, q = post({"sku": sku, "qty": qty})
        # 11-29 13:20: the window opened in 15 s but the agent slept 300 s and missed it; a short wait is waited here, once
        if st == 429 and not out and not waited and float(q.get("wait") or 999) <= 45:
            waited = True
            if not sim: time.sleep(float(q.get("wait")) + 1)
            last = time.monotonic(); st, q = post({"sku": sku, "qty": qty})
        if st == 429: return {"ok": True, "window_closed": True, "wait": q.get("wait"), "bought": out}
        if st != 402 or not q.get("quote"): out.append({"sku": sku, "status": "no_quote", "http": st}); continue
        total, n = int(q["total"]), len(q.get("units") or []) or qty
        grades = [str(u.get("grade")).upper() for u in (q.get("units") or []) if isinstance(u, dict) and u.get("grade")]
        if sku in (args.get("a_only") or cj.get("a_only", [])) and any(g != "A" for g in grades):   # 11-28 14:20 user: the vacuum test only in A grade
            out.append({"sku": sku, "status": "not_a", "grades": grades}); continue
        if "C" in grades and qty > 1 and len(grades) > 1:
            # 11-29 13:20: one C unit in a lot of 5 sent the whole 취나물 lot back four windows in a row; ask for one unit instead
            if not sim: time.sleep(max(0.0, 10.5 - (time.monotonic() - last)))
            last = time.monotonic(); st, q = post({"sku": sku, "qty": 1})
            if st == 429: return {"ok": True, "window_closed": True, "wait": q.get("wait"), "bought": out}
            if st != 402 or not q.get("quote"): out.append({"sku": sku, "status": "no_quote", "http": st}); continue
            qty, total, n = 1, int(q["total"]), len(q.get("units") or []) or 1
            grades = [str(u.get("grade")).upper() for u in (q.get("units") or []) if isinstance(u, dict) and u.get("grade")]
        if "C" in grades:   # customers pass over C grade (11-26 13:00): the quote shows each unit's grade before we pay
            out.append({"sku": sku, "status": "grade_c", "grades": grades}); continue   # not paid: the quote lapses
        sh = c.get("shelf_hours") or 0
        lefts = [(float(u["expires_at"]) - time.time()) / 3600 for u in (q.get("units") or []) if isinstance(u, dict) and u.get("expires_at")]
        # 11-29 13:55: spinach (11 sold in the market in 2 h, ours out, customers asking) came back too_old at 22 h of 48 h
        # every window. A kind we sold 4+ of in 12 h sells within hours: 0.4 of shelf is enough for it.
        if sh and lefts and min(lefts) < (0.5 if sh < 720 else 0.3) * sh * (0.8 if sold12.get(sku, 0) >= 4 and sh < 720 else 1):
            out.append({"sku": sku, "status": "too_old", "hours_left": round(min(lefts), 1), "shelf_hours": sh}); continue   # not paid: the quote lapses
        mcr = float((args.get("max_cost_ratio") or cj.get("max_cost_ratio") or {}).get(sku, 0.65))   # per-kind limit (11-28 14:30: the vacuum sells at 0.85 of list)
        if total / n > mcr * c["list_price"]: out.append({"sku": sku, "status": "too_dear", "unit_cost": total // n}); continue
        if total > 0.10 * bal or bal - total < max(floor, int(cj.get("breadth_floor", 0)) if sku not in core else floor): out.append({"sku": sku, "status": "cash_guard", "total": total}); continue
        if any(r["quote"] == q["quote"] for r in rec): continue
        rec.append({"quote": q["quote"], "sku": sku, "total": total, "status": "sending", "ts": time.time()})
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(rec[-300:]))
        pay = q["pay"]
        tx = kit.pay(pay["to"], int(pay["wei"]), pay.get("data", ""), role="shop")
        rec[-1].update(status="paid", tx=tx); p.write_text(json.dumps(rec[-300:]))
        st2, r2 = post({"quote": q["quote"], "tx_hash": tx})
        rec[-1]["status"] = "bought" if st2 < 300 else f"submit_{st2}"; p.write_text(json.dumps(rec[-300:]))
        bal -= total; room -= n; keep_room -= n; have[sku] = have.get(sku, 0) + n
        out.append({"sku": sku, "status": rec[-1]["status"], "qty": n, "total": total})
    return {"ok": True, "stock_units": MAX_UNITS - room, "bought": out}
