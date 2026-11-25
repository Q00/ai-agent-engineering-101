#!/usr/bin/env python3
"""HQ marketing team, part 1 (code only, no model): the market price sheet.

    python marketing_prices.py --dir <round-4 dir> [--market URL] [--name 아마-ZONE]

Runs outside the agent (a meta-harness job on the VPS, every 20 minutes). It reads the public ledger from where it
stopped last time, keeps the last 6 hours of other shops' settled sales, and writes
  <dir>/data/prices.json      {"updated_at", "window_hours", "skus": {sku: {grade: {"min", "median", "n"}}}}
  <dir>/hq/market_summary.json  what sold most in the window (for the Codex brief)
The agent's own shop tool reads data/prices.json and prices by policy.json (price.dynamic). This script sets no price.
"""
import argparse
import json
import statistics
import time
import urllib.request
from pathlib import Path


def get(url):
    req = urllib.request.Request(url, headers={"user-agent": "amazone-hq-marketing"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--market", default="https://market.ourolabs.ai")
    ap.add_argument("--name", default="아마-ZONE")
    ap.add_argument("--hours", type=float, default=6)
    a = ap.parse_args()
    root = Path(a.dir)
    hq, data = root / "hq", root / "data"
    hq.mkdir(exist_ok=True)
    data.mkdir(exist_ok=True)
    state_p = hq / "market_state.json"
    try:
        state = json.loads(state_p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {"after": 0, "sales": [], "shops": {}}

    after = state["after"]
    while True:                                           # the ledger gives 500 entries a page
        page = get(f"{a.market}/api/ledger?after={after}")
        rows = page if isinstance(page, list) else page.get("entries", [])
        if not rows:
            break
        for x in rows:
            d = x.get("data") or {}
            if x.get("kind") == "join" and d.get("url"):
                state["shops"][d["url"].rstrip("/")] = d.get("name")
            if x.get("kind") == "settle" and d.get("sku") and d.get("amount") is not None:
                state["sales"].append({"ts": x["ts"], "shop": str(d.get("shop", "")).rstrip("/"), "sku": d["sku"],
                                       "name": d.get("name"), "grade": d.get("grade"), "amount": int(d["amount"])})
                if state["shops"].get(str(d.get("shop", "")).rstrip("/")) == a.name:
                    state.setdefault("ours", {}).setdefault(d["sku"], {"bought": 0, "sold": 0})["sold"] += 1
            if x.get("kind") == "supply" and d.get("shop") == a.name and d.get("sku"):
                o = state.setdefault("ours", {}).setdefault(d["sku"], {"bought": 0, "sold": 0})
                o["bought"] += int(d.get("qty") or 0)
                o["cost_sum"] = o.get("cost_sum", 0) + int(d.get("total") or 0)      # what we really paid, for the plan's expected cost
                o["cost_qty"] = o.get("cost_qty", 0) + int(d.get("qty") or 0)
                o["last_buy"] = x["ts"]
        after = rows[-1]["seq"]
        if len(rows) < 500:
            break
    now = time.time()
    state["after"] = after
    state["sales"] = [s for s in state["sales"] if s["ts"] >= now - a.hours * 3600]
    state_p.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")

    others = [s for s in state["sales"] if state["shops"].get(s["shop"]) != a.name]
    by = {}
    for s in others:
        by.setdefault(s["sku"], {}).setdefault(s["grade"] or "?", []).append(s["amount"])
    sheet = {sku: {g: {"min": min(v), "median": int(statistics.median(v)), "n": len(v)} for g, v in grades.items()}
             for sku, grades in by.items()}
    (data / "prices.json").write_text(json.dumps(
        {"updated_at": int(now), "window_hours": a.hours, "source": "HQ marketing, public ledger settles of other shops",
         "skus": sheet}, ensure_ascii=False), encoding="utf-8")

    try:
        catalog = {c["sku"]: c for c in get(f"{a.market}/api/catalog")}
    except Exception:
        catalog = {}
    top = {}
    for s in others:
        t = top.setdefault(s["sku"], {"sku": s["sku"], "name": s["name"], "n": 0, "amounts": [], "shops": set()})
        t["n"] += 1
        t["amounts"].append(s["amount"])
        t["shops"].add(state["shops"].get(s["shop"], "?"))
    rows = []
    for t in sorted(top.values(), key=lambda t: -t["n"])[:80]:
        c = catalog.get(t["sku"], {})
        rows.append({"sku": t["sku"], "name": t["name"], "category": (c.get("category") or "").split(">")[-1],
                     "list_price": c.get("list_price"), "kind": c.get("kind"), "shelf_hours": c.get("shelf_hours"), "sold": t["n"],
                     "median_price": int(statistics.median(t["amounts"])), "min_price": min(t["amounts"]),
                     "shops_selling": len(t["shops"])})
    ours = [s for s in state["sales"] if state["shops"].get(s["shop"]) == a.name]
    (hq / "market_summary.json").write_text(json.dumps(
        {"updated_at": int(now), "window_hours": a.hours, "market_sales": len(others), "our_sales": len(ours),
         "top": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    stock = {}                                            # what is really on our shelf now, by SKU (public list)
    try:
        stock = next((x.get("stock") or {} for x in get(f"{a.market}/api/shops")["shops"] if x["name"] == a.name), {})
    except Exception:
        stock = None
    plan = buy_plan(root, rows, state.get("ours", {}), now, stock, catalog)
    (data / "buy_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    try:                                                  # the mini app's top bar (app/status.json), same run, no model
        import subprocess, sys
        subprocess.run([sys.executable, str(Path(__file__).with_name("app_status.py")), "--dir", str(root), "--market", a.market,
                        "--name", a.name], timeout=120, capture_output=True)
        subprocess.run([sys.executable, str(Path(__file__).with_name("customer_memory.py")), "--dir", str(root), "--market", a.market,
                        "--name", a.name], timeout=120, capture_output=True)   # what customers said about us on the forum
    except Exception:
        pass
    print(f"[marketing] ledger at {after}; {len(others)} sales of other shops in {a.hours:g} h, {len(sheet)} SKUs priced, "
          f"our sales {len(ours)}; buy plan {len(plan['items'])} items")


MIN_SOLD = 5                                              # sold at other shops in the window (3 from 13:40 to 14:45 on 11-25)
MIN_MARGIN = 400                                          # credits a unit must leave at the market median after fee, gas and 5%
GAS_SHARE = 103                                           # a supply transfer costs about 205 credits of gas; 2 units a transfer


FAMILIES = ("계란", "란 ", "김치", "시금치", "쌈채소", "콩나물", "부추", "상추", "가자미", "고등어", "사과", "두부", "취나물", "귀리", "쌀",
            "두유", "우유", "요거트", "생수", "빵")


def family(name):
    """The product family of a name, so that two SKUs of spinach count as spinach (11-25 19:30: the plan wanted 4 more
    of one spinach SKU while 5 of another were on the shelf)."""
    return next((f.strip() for f in FAMILIES if f in str(name)), None)


def buy_plan(root, top, ours, now, stock=None, catalog=None):
    """The rule-based buy plan the shop's supply tool executes (HQ rule, no model). An item qualifies when it is food,
    lists at or under policy.stock.never... and prefer limits, sold at least MIN_SOLD times in the window at other
    shops, and its market median leaves our floor margin even at a pessimistic cost. We hold at most one lot of an
    SKU: an SKU we bought and have not sold out is not bought again; an SKU that sold out here is rebought first.
    max_unit_cost is the dearest unit cost at which the market median still covers cost + fee (1% + 210) + 5%:
    the tool must refuse a quote above it. The tool also checks the real inventory, the window and the limits."""
    policy = json.loads((root / "policy.json").read_text(encoding="utf-8"))
    st = policy.get("stock", {})
    qty = int(st.get("buy_units_per_sku", 2))
    cap_window = int(st.get("max_per_window", 100000))
    max_skus = int((st.get("sku_count") or [10, 30])[1])
    depth = int(st.get("core_depth", qty))             # units to keep of what sells here (HQ 11-25: 4)
    day = int(now // 3600)                               # the customers' day: one real hour
    event = [n for n in (day, day + 1, day + 2) if n % 5 == 0 or n % 30 == 25]   # market day / payday now or within 2 h
    extra = int(st.get("event_extra_depth", 2)) if event else 0   # more of what sells, bought before the crowd comes
    shelf = {t["sku"]: t.get("shelf_hours") or 0 for t in top}

    def depth_of(sku):
        """Units to keep of an SKU. Fresh food ages into clearance: on 11-25 16 units were under 12 h. So the event extra
        is only for what keeps 96 h or more, and what keeps a day (fish) is never held deeper than 2."""
        h = shelf.get(sku, 0)
        return min(depth, 2) if h and h <= int(st.get("short_shelf_hours", 24)) else depth + (extra if h >= int(st.get("event_extra_min_shelf_hours", 96)) else 0)
    have = {s: o["bought"] - o["sold"] for s, o in ours.items()}
    if stock is not None:                                # the shelf itself beats the ledger sum (expired units are gone)
        have = {s: int(stock.get(s, 0)) for s in set(have) | set(stock)}
    fam = {}
    for s_, n_ in (stock or {}).items():
        f = family((catalog or {}).get(s_, {}).get("name"))
        if f: fam[f] = fam.get(f, 0) + int(n_)
    held = {s for s, o in ours.items() if (have.get(s, 0) > 0 if stock is not None else o["bought"] > o["sold"])
            and now - o.get("last_buy", 0) < 4 * 86400}
    selling = {s: o["sold"] for s, o in ours.items() if o["sold"] and 0 < have[s] < depth_of(s)}   # sells here: keep it deep
    held -= set(selling)                                 # top these up: buy back what was sold
    sold_out = {s for s, o in ours.items() if o["bought"] and o["sold"] and (have.get(s, 0) == 0 if stock is not None else o["sold"] >= o["bought"])}
    items, total = [], 0
    ranked = sorted(top, key=lambda t: (t["sku"] not in sold_out and t["sku"] not in selling, -t["sold"]))   # what sold out here first, then the market's best sellers
    for t in ranked:
        lp = t.get("list_price") or 0
        if t.get("kind") != "food" or not lp or lp > 30000 or t["sold"] < MIN_SOLD or t["sku"] in held:
            continue
        max_unit_cost = int((t["median_price"] * 0.97 * 0.99 - 210 - GAS_SHARE) / 1.10)   # our floor <= our target price
        mine = ours.get(t["sku"]) or {}
        expect = int(mine["cost_sum"] / mine["cost_qty"]) if mine.get("cost_qty") else int(lp * 0.55)   # what we paid; else 55% of list
        if expect * 0.92 > max_unit_cost:
            continue                                                     # no margin even at a good draw; the supply tool
        # refuses any quote above max_unit_cost, so a plan line never costs more than a look. (11-25 19:20-19:30: the
        # test was "60% of list > max" and it dropped eggs and kimchi, our two best sellers, while eggs were at 0.)
        margin = int(t["median_price"] * 0.97 * 0.99 - 210 - expect - GAS_SHARE)   # at our price: 3% under the median
        if margin < (MIN_MARGIN // 2 if t["sku"] in sold_out or t["sku"] in selling else MIN_MARGIN):   # proven here: half the bar
            continue                                                     # sells, but leaves too little (cheap items)
        new_ok = st.get("new_skus", True) or any(c in (t.get("category") or "") for c in st.get("new_sku_categories") or [])
        if not new_ok and t["sku"] not in sold_out and t["sku"] not in selling:
            continue                                                     # HQ: no new SKUs until sales are normal
        d = depth_of(t["sku"])
        n = min(qty, d - have[t["sku"]]) if t["sku"] in selling else min(d, 4) if t["sku"] in sold_out else qty
        f = family(t["name"])
        if f:                                            # the family's units on the shelf and already in this plan count
            room = d - fam.get(f, 0)
            if room <= 0:
                continue
            n = min(n, room)
            fam[f] = fam.get(f, 0) + n
        if total + expect * n > cap_window or len(held) + len(selling) + len(items) >= max_skus + (t["sku"] in selling):
            break
        total += expect * n
        items.append({"sku": t["sku"], "name": t["name"], "qty": n, "top_up": t["sku"] in selling, "max_unit_cost": max_unit_cost,
                      "expected_unit_cost": expect, "market_median": t["median_price"], "sold_6h": t["sold"], "expected_margin": margin,
                      "why": "rebuy: sold out here" if t["sku"] in sold_out else "top up: sells here" if t["sku"] in selling
                      else "new: sells often at other shops"})
    return {"generated_at": int(now), "valid_seconds": 2400, "by": "HQ marketing rule (no model)",
            "max_total_credits": cap_window, "max_stock_cost": int(st.get("max_stock_cost", 600000)),
            "gap_seconds": 11, "held_by_ledger": sorted(held), "event_within_2h": bool(event), "depth": depth, "event_extra": extra, "items": items}


if __name__ == "__main__":
    main()
