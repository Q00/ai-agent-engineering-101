#!/usr/bin/env python3
"""HQ 마케팅팀 (code only, no model): the market's prices and products.

    python marketing_prices.py --dir <round-4 dir> [--market URL] [--name 아마-ZONE]

Runs outside the agent, every 20 minutes. The owner's split (11-25 19:50): marketing studies the market (prices,
products); the review team studies people (review_team.py). From the public ledger and catalog it writes
  <dir>/data/prices.json        the price sheet by SKU and grade (the answering tool prices from it)
  <dir>/data/products.json      the product DB: market side and our side of every SKU that matters
  <dir>/data/buy_plan.json      the buy plan the supply tool executes (SCM rule)
  <dir>/hq/market_summary.json  what sold most in the window
  <dir>/data/sellers.json       what other shops advertise on the forum (posts, promotions, prices by product family)
It sets no price and buys nothing. The same run starts the other HQ jobs (app status, review team, supply bell).
"""
import math, argparse, os, subprocess, sys
import json
import statistics
import time
import urllib.request
from pathlib import Path


def get(url):
    req = urllib.request.Request(url, headers={"user-agent": "amazone-hq-marketing"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


INV_CAP = 100000   # 12-02 15:4x (diagnosis): 150,000 -> 100,000; under 150k the shelf's growth was taken off and the mixed-grade supply bought 167,303 in two hours


def adj_ratio(bought, revenue, inv_now, inv_6h, cap=INV_CAP):
    """Owner 12-01 16:3x ('네, 바꿔', via diagnosis): six-hour buying over selling, less what went onto the shelf (inv_cost now
    minus six hours ago; a shrinking shelf adds back). The plain ratio when the shelf is over cap (INV_CAP: no endless piling)
    or a snapshot is missing (no metrics row within 40 minutes of six hours ago)."""
    if not revenue: return 0.0
    if inv_now is None or inv_6h is None or inv_now > cap: return bought / revenue
    return (bought - (inv_now - inv_6h)) / revenue


def inv_at(rows, t):
    """inv_cost of the metrics row nearest t, if one is within 40 minutes."""
    near = min(rows, key=lambda r: abs(float(r.get("ts") or 0) - t), default=None)
    if near is None or abs(float(near.get("ts") or 0) - t) > 2400: return None
    return (near.get("h6") or {}).get("inv_cost")


def metric_rows(root):
    try: return [json.loads(l) for l in (Path(root) / "hq" / "metrics.jsonl").read_text(encoding="utf-8").splitlines()[-40:]]
    except (OSError, ValueError): return []


def inv_live(rows, buys, now, max_age=2400):
    """12-04 (diagnosis): the freeze read the 11:40 row (161,699) after 11:41 bought 27,632, so 189,331 passed a 180k line.
    The last metrics row's inv_cost plus what supply bought after that row (sales not taken off); no row within 40 min -> None."""
    if not rows or now - float(rows[-1].get("ts") or 0) > max_age: return None
    v, t0 = (rows[-1].get("h6") or {}).get("inv_cost"), float(rows[-1].get("ts") or 0)
    return None if v is None else int(v + sum(float(b.get("credits") or 0) for b in buys if float(b.get("ts") or 0) > t0))


def bought_rows(root):
    try: return [r for r in map(json.loads, (l for l in (Path(root) / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-4000:] if '"bought"' in l))
                 if r.get("type") == "supply" and r.get("status") == "bought"]
    except (OSError, ValueError): return []


assert inv_live([{"ts": 100, "h6": {"inv_cost": 161699}}], [{"ts": 160, "credits": 27632}, {"ts": 90, "credits": 5}], 400) == 189331
assert inv_live([{"ts": 0, "h6": {"inv_cost": 1}}], [], 3000) is None and inv_live([], [], 1) is None


assert round(adj_ratio(346041, 354317, 95805, 50406), 2) == 0.85                   # under 100,000: the shelf's growth (45,399) is taken off
assert round(adj_ratio(346041, 339000, 144347, 90406), 2) == 1.02                  # over 100,000 (15:37: 144,347): the plain ratio
assert adj_ratio(346041, 339000, 135805, None) == 346041 / 339000                  # no snapshot six hours ago: the plain ratio


def boost_off(root, bo, now):
    """'' while a target increase may stand, else why not: six-hour buying over six-hour sales (spend_ratio), or the round's
    cash under the line, or the increase past its hours. 11-29 23:00 (owner, CASH-3W6): the cash swings by up to 50,000 every
    20 minutes (a window pays for its units at once, their sales settle over the next 20-40 minutes), so one snapshot taken
    just after a window read -48,403 and +5,898 twenty minutes later. Both numbers are the median of the snapshots of the last
    70 minutes in hq/metrics.jsonl (three, every 20 minutes); none that recent: the increase waits."""
    if not bo: return ""
    # owner 11-30 09:50 ('다시 켜기', '네, 복원해'): the boost is not ended by a clock (at 02:00 it ran out unjudged and the market's
    # best seller had no line for seven hours); a recorded verdict ends it, and the money guards below hold it.
    if bo.get("verdict"): return f"verdict: {str(bo['verdict'])[:60]}"
    try:
        lines = (Path(root) / "hq" / "metrics.jsonl").read_text(encoding="utf-8").splitlines()[-6:]
        snaps = [r.get("h6") or {} for r in map(json.loads, lines) if now - float(r.get("ts") or 0) <= 70 * 60]
    except (OSError, ValueError):
        snaps = []
    if not snaps: return "no metrics"                     # cannot see the money: the increase waits
    mrows = metric_rows(root)                          # 16:3x: each snapshot's ratio less the shelf's six-hour growth (adj_ratio)
    ratios = [adj_ratio(h["bought_6h"], h["revenue"], h.get("inv_cost"), inv_at(mrows, float(r.get("ts") or 0) - 6 * 3600))
              for r in mrows[-6:] if now - float(r.get("ts") or 0) <= 70 * 60 for h in [r.get("h6") or {}] if h.get("revenue") and h.get("bought_6h") is not None]
    cashes = [h["cash_net_round"] for h in snaps if h.get("cash_net_round") is not None]
    if ratios and statistics.median(ratios) > float(bo.get("stop_spend_ratio", 1.0)): return f"spend_ratio {statistics.median(ratios):.2f} (median of {len(ratios)})"
    if cashes and statistics.median(cashes) < float(bo.get("revert_cash", -50000)): return f"cash_round {int(statistics.median(cashes))} (median of {len(cashes)})"
    return ""


def expansion_spent(root, ex):
    """Credits paid for the expansion SKUs (ex["base"] keys) since ex["since"], from data/book.jsonl."""
    tot = 0.0
    try:
        for line in (Path(root) / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-4000:]:
            if '"bought"' not in line: continue
            r = json.loads(line)
            if r.get("type") == "supply" and r.get("status") == "bought" and r.get("sku") in (ex.get("base") or {}) and r.get("ts", 0) >= float(ex.get("since", 0)):
                tot += float(r.get("credits") or 0)
    except (OSError, ValueError):
        pass
    return tot


def round_robin(items):
    """The plan's lines in rounds: each SKU's first line (in the given order), then each SKU's second, and so on."""
    groups, order = {}, []
    for i in items:
        if i["sku"] not in groups: groups[i["sku"]] = []; order.append(i["sku"])
        groups[i["sku"]].append(i)
    out, k = [], 0
    while len(out) < len(items):
        out += [groups[s][k] for s in order if k < len(groups[s])]; k += 1
    return out


assert [i["sku"] for i in round_robin([{"sku": "e"}, {"sku": "e"}, {"sku": "e"}, {"sku": "k"}, {"sku": "m"}, {"sku": "m"}])] == ["e", "k", "m", "e", "m", "e"]


def _sub(cmd, **kw):
    """subprocess.run for the HQ teams of the 20-minute job; a failure leaves its last error line in hq/marketing.log (11-30: metrics.py
    died on every run for 1.5 h with its output captured and thrown away, and nobody saw the KeyError)."""
    try: r = subprocess.run(cmd, **kw)
    except subprocess.TimeoutExpired:                     # one slow team must not stop the ones after it (app_status takes ~108 s of 120)
        print(f"[hq] {Path(cmd[1]).name} failed (timeout {kw.get('timeout')} s)"); return None
    if r.returncode:
        err = [l for l in (r.stderr or b"").decode("utf-8", "replace").splitlines() if l.strip()]
        print(f"[hq] {Path(cmd[1]).name} failed ({r.returncode}): {err[-1][:200] if err else ''}")
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--market", default="https://market.ourolabs.ai")
    ap.add_argument("--name", default="아마-ZONE")
    ap.add_argument("--hours", type=float, default=6)
    a = ap.parse_args()
    root = Path(a.dir)
    global REF
    try: REF = float((json.loads((root / "policy.json").read_text(encoding="utf-8")).get("price") or {}).get("ref_share", 0.97))
    except (OSError, ValueError): pass
    hq, data = root / "hq", root / "data"
    hq.mkdir(exist_ok=True)
    data.mkdir(exist_ok=True)
    state_p = hq / "market_state.json"
    try:
        state = json.loads(state_p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {"after": 0, "sales": [], "shops": {}}
    if "cust" not in state: state = {"after": 0, "sales": [], "shops": {}, "cust": {}, "our_buyers": []}   # rebuilt once, with the baskets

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
            if x.get("kind") == "settle" and d.get("sku") and d.get("buyer"):   # every customer's basket, at any shop (the ledger is public)
                b = state.setdefault("cust", {}).setdefault(d["buyer"], {})
                b[d["sku"]] = b.get(d["sku"], 0) + 1
                if state["shops"].get(str(d.get("shop", "")).rstrip("/")) == a.name and d["buyer"] not in state.setdefault("our_buyers", []):
                    state["our_buyers"].append(d["buyer"])
            if x.get("kind") == "settle" and d.get("sku") and d.get("amount") is not None:
                state["sales"].append({"ts": x["ts"], "shop": str(d.get("shop", "")).rstrip("/"), "sku": d["sku"],
                                       "name": d.get("name"), "grade": d.get("grade"), "amount": int(d["amount"])})
                state.setdefault("sales24", []).append({"ts": x["ts"], "sku": d["sku"], "grade": d.get("grade"), "amount": int(d["amount"])})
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
    # 12-01 13:50: the caps' 24-hour medians read "sales", which holds a.hours (6); 새청무 B came out 11,830 (6 h) not 12,120 (24 h)
    state["sales24"] = [s for s in state.get("sales24", []) if s["ts"] >= now - 86400]
    state_p.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")

    cash_ledger(hq, a.market, a.name, state["shops"])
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
    try:                                                  # what the wholesale market carries, by name, for the answers about missing items
        if catalog: (data / "catalog_names.json").write_text(json.dumps({"updated_at": int(now), "n": len(catalog),
            "food": " | ".join(str(c.get("name")) for c in catalog.values() if c.get("kind") == "food"),
            "goods": " | ".join(str(c.get("name")) for c in catalog.values() if c.get("kind") != "food"),
            "cats": " | ".join(sorted({str(c.get("category") or "").split(">")[-1] for c in catalog.values()})),   # 티슈 is in no product name, but a category
            # what the owner decided not to buy: the answer makes no promise to bring it in
            "no_promise": " | ".join(str(catalog[k].get("name")) for k in (json.loads((root / "policy.json").read_text(encoding="utf-8")).get("stock", {}).get("no_buy") or []) if k in catalog)},
            ensure_ascii=False), encoding="utf-8")
    except OSError: pass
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
        shops_all = get(f"{a.market}/api/shops")["shops"]
        stock = next((x.get("stock") or {} for x in shops_all if x["name"] == a.name), {})
    except Exception:
        stock, shops_all = None, []
    try:                                                  # 12-05 16:xx: what Kiro Select holds, by category, for words' partner line
        ps = {}
        for p_name in ("Kiro Select", "SUNGJINHO"):           # 12-05 20:2x (AMA-ALLY): SUNGJINHO's shelf too, by SKU
            st_p = next((x.get("stock") or {} for x in shops_all if str(x.get("name", "")).startswith(p_name)), {})
            ps[p_name] = {"ts": int(now), "n": sum(1 for v in st_p.values() if v), "skus": {k: v for k, v in st_p.items() if v},
                          "text": " | ".join(f'{(catalog.get(k) or {}).get("category")} {(catalog.get(k) or {}).get("name")}' for k, v in st_p.items() if v)}
        (data / "partner_stock.json").write_text(json.dumps(ps, ensure_ascii=False), encoding="utf-8")
    except (OSError, ValueError, TypeError): pass
    oth = [s["ts"] for s in state["sales"] if state["shops"].get(s["shop"]) != a.name]
    late, early = sum(1 for t in oth if t > now - 2 * 3600) / 2, sum(1 for t in oth if now - 6 * 3600 < t <= now - 2 * 3600) / 4
    trend = min(1.2, max(0.5, late / early)) if early else 1.0           # the whole market, last 2 h against the 4 h before
    # Our customers' baskets. 11-27: our 48 repeat buyers bought 128 times here and 492 times elsewhere, and what they
    # bought elsewhere was eggs, 취나물, kimchi, tea, spinach: what we were out of. Customers use 4.5 shops on average, so
    # the win is not loyalty by discount but being in stock with what OUR customers buy.
    cust, mine = state.get("cust", {}), set(state.get("our_buyers", []))
    basket = {}
    for b in mine:
        for sku, n in cust.get(b, {}).items(): basket[sku] = basket.get(sku, 0) + n
    bucket, staples = int(now // (6 * 3600)) * 6 * 3600, {}             # said at most once in six hours to a customer
    for b in mine:
        top2 = sorted(((n, sku) for sku, n in cust.get(b, {}).items() if n >= 2 and catalog.get(sku, {}).get("name")), reverse=True)[:2]
        if top2: staples[b] = [{"ts": bucket, "kind": "staple", "sku": sku, "item": catalog[sku]["name"], "times": n} for n, sku in top2]
    (data / "staples.json").write_text(json.dumps(staples, ensure_ascii=False), encoding="utf-8")
    plan = buy_plan(root, rows, state.get("ours", {}), now, stock, catalog, trend, basket)
    try:                                                  # 12-12 20:3x (diagnosis): rice first qty 3, core four kept at 4 A/B; off 12-14 18:00
        import core_floor
        plan = core_floor.apply(plan, now)
        # 12-14 16:3x (diagnosis): 취나물 shelf goal 2 A/B on the last day, not the core floor of 4
        ab_cn = int(((plan.get("judgment") or {}).get("G02f9f99c") or {}).get("ab_on_shelf") or 0)
        plan["items"] = [dict(i, qty=min(int(i["qty"]), 2 - ab_cn), want=min(int(i.get("want") or i["qty"]), 2 - ab_cn)) if i.get("sku") == "G02f9f99c" else i
                         for i in plan.get("items") or [] if i.get("sku") != "G02f9f99c" or ab_cn < 2]
    except Exception as e:
        print(f"[marketing] core floor skipped: {type(e).__name__}: {e}")
    try:                                                  # 12-09 owner '승인' (hq/closeout_plan.md): 12-14 18:00-21:00 per-SKU cap
        import closeout
        plan = closeout.apply(root, plan, ours, stock or {}, now)
    except Exception as e:
        print(f"[marketing] closeout cap skipped: {type(e).__name__}: {e}")
    assert all({"sku", "qty", "max_unit_cost", "top_up"} <= set(i) for i in plan.get("items", [])), "a plan line lost a key the supply tool needs"
    product_db(root, rows, sheet, state.get("ours", {}), stock or {}, catalog, plan, now)
    try:
        sw = seller_watch(root, a.market, a.name, now)
        print(f"[marketing] sellers: {len(sw['shops'])} shops posted in 3 h, ours {sw['our_posts']}; most advertised {list(sw['families'])[:5]}")
    except Exception as e:
        print(f"[marketing] seller watch failed: {type(e).__name__}: {e}")
    (data / "buy_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    try:                                                  # 12-05 20:2x (AMA-ALLY): the four-hour referral count, read only, no money moves
        import referral_settle
        rs = referral_settle.run(root, now)
        if rs: print(f"[marketing] referral settle {rs['slot']}: {rs['by_shop']}")
    except Exception as e:
        print(f"[marketing] referral settle failed: {type(e).__name__}: {e}")
    try:                                                  # 12-04 (diagnosis): buy_plan.json is overwritten; one line a plan keeps each window's caps
        jd = plan.get("judgment") or {}
        with open(root / "hq" / "plan_log.jsonl", "a", encoding="utf-8") as f:
            # 12-06 (diagnosis): 23:00 had 0 lines and the reason was gone with the overwritten plan; the top three skip reasons stay here
            import collections, re
            why = collections.Counter(re.sub(r"[0-9,]+", "#", str(v))[:40] for v in (plan.get("skipped") or {}).values()).most_common(3)
            f.write(json.dumps({"ts": int(now), "lines": [{"sku": i["sku"], "qty": i["qty"], "caps": i.get("caps"), "rank": i.get("rank"),
                                "ab_on_shelf": (jd.get(i["sku"]) or {}).get("ab_on_shelf")} for i in plan.get("items", [])], "why_not": why}, ensure_ascii=False) + "\n")
    except OSError:
        pass
    try:                                                  # the mini app's top bar (app/status.json), same run, no model
        # 11-30: metrics (it feeds the boost guard and the alarms) and the wholesale bell run first; the slow ones after them
        _sub([sys.executable, str(Path(__file__).with_name("metrics.py")), "--dir", str(root)], timeout=120, capture_output=True)
        if os.path.realpath(str(root)) == os.path.realpath("/home/market/ai-agent-engineering-101/submissions/25620024/round-4"):   # 12-12: a checkout paid twice -> refund_due + care + approval ask (no money)
            _sub([sys.executable, str(Path(__file__).with_name("double_pay.py")), "--dir", str(root)], timeout=150, capture_output=True)
        if os.path.realpath(str(root)) == os.path.realpath("/home/market/ai-agent-engineering-101/submissions/25620024/round-4"):   # 23:4x: no bell for a copy (dry runs, tests)
            subprocess.Popen([sys.executable, str(Path(__file__).with_name("supply_bell.py")), "--dir", str(root), "--market", a.market],
                             start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _sub([sys.executable, str(Path(__file__).with_name("app_status.py")), "--dir", str(root), "--market", a.market,
                        "--name", a.name], timeout=240, capture_output=True)   # 12-01: it passed 120 s; it runs after metrics and the bell
        # The other HQ teams share this 20-minute run (one scheduler, separate scripts and outputs):
        _sub([sys.executable, str(Path(__file__).with_name("review_team.py")), "--dir", str(root), "--market", a.market,
                        "--name", a.name], timeout=120, capture_output=True)   # 리뷰팀: forum and reviews -> the member DB
        _sub([sys.executable, str(Path(__file__).with_name("apply.py")), "--dir", str(root)],
                       timeout=60, capture_output=True)                        # 실행기: carry out and judge the consultant's proposals (no model)
        _sub([sys.executable, str(Path(__file__).with_name("org_map.py")), "--dir", str(root)],
                       timeout=60, capture_output=True)                        # 감사팀: the wiring map with file ages (app/org.json)
    except Exception as e:
        print(f"[hq] HQ teams block failed: {type(e).__name__}: {e}")   # 11-30: this was 'pass' and hid a NameError for 2 hours
    try:                                                  # the card's rank line, only when first (hq/card_badge.py)
        import card_badge; card_badge.compute(root, a.market, now)
    except Exception as e: print(f"[marketing] card badge skipped: {type(e).__name__}: {e}")
    print(f"[marketing] ledger at {after}; {len(others)} sales of other shops in {a.hours:g} h, {len(sheet)} SKUs priced, "
          f"our sales {len(ours)}; buy plan {len(plan['items'])} items")


MIN_SOLD = 5                                              # sold at other shops in the window (3 from 13:40 to 14:45 on 11-25)
MIN_MARGIN = 400                                          # credits a unit must leave at the market median after fee, gas and 5%
C_UNDER, A_FROM = 0.445, 0.535                              # unit cost / list price: under 0.445 is a C draw (max seen 0.439), from 0.535 an A draw (max B seen 0.53)
REF = 0.97                                                   # our price / the market median of the same grade: policy.price.ref_share, set in main()
GAS_SHARE = 103                                           # a supply transfer costs about 205 credits of gas; 2 units a transfer


def seller_watch(root, market, name, now):
    """마케팅팀 reads the sellers' side of the forum too (the owner, 11-25 19:55): what other shops advertise. Keeps three
    hours of shop posts and writes data/sellers.json: per shop how often it posts, whether it runs a promotion, its
    newest post; per product family how many shop posts name it and the prices they quote."""
    import re
    sp = root / "hq" / "seller_forum_state.json"
    try: st = json.loads(sp.read_text(encoding="utf-8"))
    except (OSError, ValueError): st = {"since": 0, "posts": []}
    since = st["since"]
    if not since:                                          # first run: the newest page only
        page = get(f"{market}/api/forum?limit=100")
        st["posts"], since = [p for p in page if p.get("role") == "shop"], (page[-1]["id"] if page else 0)
    while since:
        page = get(f"{market}/api/forum?since={since}&limit=100")
        if not page: break
        st["posts"] += [p for p in page if p.get("role") == "shop"]
        since = page[-1]["id"]
        if len(page) < 100: break
    st["since"] = since
    st["posts"] = [{k: p[k] for k in ("id", "ts", "author", "text", "likes", "dislikes") if k in p} for p in st["posts"] if p["ts"] > now - 3 * 3600][-900:]
    sp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    promo = re.compile(r"특가|할인|세일|행사|이벤트|덤|쿠폰|무료|1\+1|떨이|임박")
    shops, fams = {}, {}
    for p in st["posts"]:
        if p["author"] == name: continue
        sh = shops.setdefault(p["author"], {"posts": 0, "promo_posts": 0, "likes": 0, "newest": "", "newest_at": ""})
        sh["posts"] += 1; sh["promo_posts"] += bool(promo.search(p["text"])); sh["likes"] += p.get("likes") or 0
        sh["newest"], sh["newest_at"] = p["text"][:220], time.strftime("%H:%M", time.gmtime(p["ts"] + 9 * 3600))
        for line in re.split(r"[\n/;]", p["text"]):
            f = family(line)
            if not f: continue
            fm = fams.setdefault(f, {"posts": 0, "shops": set(), "prices": []})
            fm["posts"] += 1; fm["shops"].add(p["author"])
            fm["prices"] += [int(x.replace(",", "")) for x in re.findall(r"(\d{1,3}(?:,\d{3})+|\d{4,6})\s*(?:크레딧|원|credits)", line)][:2]
    ours = [p for p in st["posts"] if p["author"] == name]
    out = {"updated_at": int(now), "window_hours": 3, "by": "HQ 마케팅팀 (sellers' forum posts; no model)",
           "our_posts": len(ours), "our_likes": sum(p.get("likes") or 0 for p in ours),
           "shops": dict(sorted(shops.items(), key=lambda kv: -kv[1]["posts"])[:30]),
           "families": {f: {"posts": v["posts"], "shops": len(v["shops"]), "price_min": min(v["prices"]) if v["prices"] else None,
                            "price_median": int(statistics.median(v["prices"])) if v["prices"] else None}
                        for f, v in sorted(fams.items(), key=lambda kv: -kv[1]["posts"])}}
    (root / "data" / "sellers.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def product_db(root, top, sheet, ours, stock, catalog, plan, now):
    """마케팅팀's product DB (data/products.json): for every SKU that sells on the market or sits on our shelf, the market
    side (what it sold, at what price by grade, how many shops) and our side (stock, bought, sold, what we paid, margin
    at our target price, whether it is in the buy plan)."""
    planned = {i["sku"]: i["qty"] for i in plan["items"]}
    rows = {t["sku"]: t for t in top}
    out = {}
    for sku in set(rows) | set(stock) | set(ours):
        t, c, o = rows.get(sku, {}), catalog.get(sku, {}), ours.get(sku, {})
        paid = int(o["cost_sum"] / o["cost_qty"]) if o.get("cost_qty") else None
        med = t.get("median_price")
        target = int(med * REF) if med else None
        out[sku] = {"name": c.get("name") or t.get("name"), "category": (c.get("category") or "").split(">")[-1], "family": family(c.get("name") or t.get("name")),
                    "list_price": c.get("list_price"), "shelf_hours": c.get("shelf_hours"),
                    "market": {"sold_6h": t.get("sold", 0), "median": med, "min": t.get("min_price"), "shops": t.get("shops_selling"), "by_grade": sheet.get(sku)},
                    "ours": {"stock": int(stock.get(sku, 0)), "bought": o.get("bought", 0), "sold": o.get("sold", 0), "paid_avg": paid,
                             "target_price": target, "margin_at_target": int(target * 0.99 - 210 - 103 - paid) if target and paid else None,
                             "in_buy_plan": planned.get(sku, 0)}}
    (root / "data" / "products.json").write_text(json.dumps({"updated_at": int(now), "by": "HQ 마케팅팀 (market prices and products; no model)",
                                                              "products": out}, ensure_ascii=False), encoding="utf-8")


def cash_ledger(hq, market, name, shops):
    """Our money, from the market ledger alone (hq/cash_state.json): every sale in (amount - shop_fee), every supply out
    (total + storage + fees), every expiry, and what each unit on the shelf cost. 11-26: the board's rank follows cash
    (Spearman 0.79 over 34 shops) and not sales (0.11); our book missed about a fifth of what the ledger says we paid."""
    p = hq / "cash_state.json"
    try: st = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError): st = {"after": 0, "events": [], "units": {}}
    if "sold" not in st: st = {"after": 0, "events": [], "units": {}, "sold": []}      # rebuilt once, with the sku of every sale
    after = st["after"]
    while True:
        rows = get(f"{market}/api/ledger?after={after}")
        rows = rows if isinstance(rows, list) else rows.get("entries", [])
        if not rows: break
        for x in rows:
            d, k = x.get("data") or {}, x.get("kind")
            if x.get("round") != 4: continue
            if k == "supply" and d.get("shop") == name:
                out = (d.get("total") or 0) + (d.get("storage") or 0) + (d.get("fees") or 0)
                st["events"].append([x["ts"], "supply", out])
                for u in d.get("units") or []: st["units"][u] = (d.get("total") or 0) / max(1, len(d["units"]))
            elif k == "settle" and shops.get(str(d.get("shop", "")).rstrip("/")) == name:
                st["events"].append([x["ts"], "sale", (d.get("amount") or 0) - (d.get("shop_fee") or 0)])
                st["sold"].append([x["ts"], d.get("sku"), d.get("grade"), (d.get("amount") or 0) - (d.get("shop_fee") or 0)])
                st["units"].pop(d.get("unit"), None)
            elif k == "expire" and (d.get("shop") == name or shops.get(str(d.get("shop", "")).rstrip("/")) == name):
                for u in d.get("units") or []: st["units"].pop(u, None)
                st["events"].append([x["ts"], "expire", d.get("cost") or 0])
                # 12-01: per SKU for the tiers' demotion. shortcut: only expiries read after this line went in, fine after six hours
                st.setdefault("expired", []).extend([x["ts"], k2] for k2 in (d.get("skus") or []))
        after = rows[-1]["seq"]
        if len(rows) < 500: break
    st["after"] = after
    p.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    return st


FAMILIES = ("계란", "란 ", "김치", "시금치", "쌈채소", "콩나물", "부추", "상추", "가자미", "고등어", "사과", "두부", "취나물", "귀리", "쌀",
            "두유", "우유", "요거트", "생수", "빵")


def family(name):
    """The product family of a name, so that two SKUs of spinach count as spinach (11-25 19:30: the plan wanted 4 more
    of one spinach SKU while 5 of another were on the shelf)."""
    return next((f.strip() for f in FAMILIES if f in str(name)), None)


# 12-01 10:20 (owner via diagnosis, '상품이 계속 병목이 되면 안되니 … 상품 운영의 전략'): three tiers by shelf life in
# policy.stock.tiers. A (720 h, market best sellers) is kept deep and never empty; B (96-168 h) turns over in about three
# hours; C (24-48 h) is shallow and bought only while it sells. The money limits are not touched: only what comes first.
def tier_of(tiers, sku, expired6):
    """'A' / 'B' / 'C' / None; an SKU with demote_expired_6h (3) or more units expired in six hours goes one step down."""
    t = next((k for k in "ABC" if sku in ((tiers or {}).get(k) or {}).get("skus", [])), None)
    if t and expired6.get(sku, 0) >= int(tiers.get("demote_expired_6h", 3)): t = {"A": "B", "B": "C", "C": "C"}[t]
    return t


def tier_floor(tiers, sku):
    a = (tiers or {}).get("A") or {}
    return int((a.get("floor") or {}).get(sku, a.get("floor_default", 3)))


def tier_target(tiers, tier, sku, sold6, target):
    """A: at least the floor and 3 hours x 1.5 of our own sales, never under the target it had. B: 3 hours of our own sales,
    not over the target it had. C: at most max_units, and only when min_sold_6h sold in six hours (else 0: not bought)."""
    if tier == "A":
        a = tiers["A"]; return max(target, tier_floor(tiers, sku), math.ceil(sold6 / 6 * float(a.get("hours", 3)) * float(a.get("mult", 1.5))))
    if tier == "B": return min(target, max(1, math.ceil(sold6 / 6 * float(tiers["B"].get("hours", 3)))))
    if tier == "C":
        c = tiers["C"]; return min(target, int(c.get("max_units", 2))) if sold6 >= int(c.get("min_sold_6h", 2)) else 0
    return target


def line_rank(tier, have, floor, stock20):
    """The window's order: 0 an A SKU under its floor, 1 B and the rest of A, 2 C and untiered lines, 3 STOCK-20 above the floor."""
    if tier == "A" and have < floor: return 0
    if stock20: return 3
    return 1 if tier in ("A", "B") else 2


def cash_cut(items, ratio, tiers):
    """Six-hour buying over selling above cut_c_ratio (0.9): C, untiered and STOCK-20 lines go; above cut_b_ratio (1.0): B and A
    over its floor go too. An A SKU under its floor (rank 0) is kept to the last."""
    if ratio > float((tiers or {}).get("cut_b_ratio", 1.0)): return [i for i in items if i.get("rank", 2) == 0]
    if ratio > float((tiers or {}).get("cut_c_ratio", 0.9)): return [i for i in items if i.get("rank", 2) <= 1]
    return items


def cap_trial_caps(caps, tr, bought, spent, n):
    """Owner 12-01 11:0x ('네, 3개 시험', rice 2kg): the B cap goes up to tr["B"] for tr["units"] units and tr["budget"] credits,
    each unit at most its share of what is left; once they are bought (or the money is spent) the usual caps come back. Our
    price follows cost (floor = cost + 10% + fees): bought at 4,400 it sells at 5,206."""
    if bought >= int(tr["units"]) or spent >= float(tr["budget"]): return caps, n
    n = min(n, int(tr["units"]) - bought)
    share = (float(tr["budget"]) - spent) / max(1, n)   # no unit of the trial, A included, above its share: the total holds
    return {"A": int(min(caps["A"], share)), "B": int(max(caps["B"], min(float(tr["B"]), share)))}, n


assert cap_trial_caps({"B": 3975, "A": 4992}, {"units": 3, "budget": 13200, "B": 4400}, 0, 0, 3) == ({"A": 4400, "B": 4400}, 3)   # in the trial a 4,400 B quote is taken; 3 x 4,400 = 13,200
assert cap_trial_caps({"B": 3975, "A": 4992}, {"units": 3, "budget": 13200, "B": 4400}, 3, 12900, 3) == ({"B": 3975, "A": 4992}, 3)   # three bought: 3,975 again


def cap_formula(median, tier, n, prev, base=None):
    """Owner 12-01 13:3x ('상한은 그동안의 판매 추이와 현금흐름을 기준으로', '네, 반영해'): a grade's cap = the public ledger's 24-hour
    settle median of that SKU and grade x 0.99 - 210 - max(100, the tier's margin: A 3%, B 5%, C 10%). Under 5 sales: prev.
    One step moves it at most 5% from prev, and it never goes 15% over the day's first cap (base: owner's risk line 7)."""
    if not median or n < 5: return prev
    raw = median * 0.99 - 210 - max(100, {"A": 0.03, "B": 0.05, "C": 0.10}.get(tier, 0.05) * median)
    if prev: raw = min(max(raw, prev * 0.95), prev * 1.05)
    if base: raw = min(raw, base * 1.15)
    return int(raw)


assert cap_formula(12120, "A", 8, None) == 11425                        # 새청무 B, market 12,120 -> 11,425
assert cap_formula(12120, "A", 8, 10000) == 10500 and cap_formula(12120, "A", 3, 10000) == 10000   # at most +5% a step; under 5 sales: unchanged
assert cap_formula(12120, "A", 8, 11000, base=9000) == 10350              # never 15% over the day's first cap


def window_left(cap, spent_window, credits):
    """supply's own check, in the plan's words: a window line is bought only while what the window really paid stays in cap."""
    return spent_window + credits <= cap


assert window_left(75000, 70000, 5000) and not window_left(75000, 70001, 5000)   # real spend reaching 75,000: the rest is not bought


def low_floors(inv, was_low, hi=150000, lo=140000):
    """12-01 19:3x (diagnosis): over hi of stock at cost the raised A floors go back to floor_low; back up only under lo."""
    if inv is None: return was_low
    return True if inv > hi else False if inv < lo else was_low


assert low_floors(161892, False) and low_floors(145000, True) and not low_floors(139000, True) and not low_floors(145000, False)


def freeze_lines(items, have, floors):
    """12-02 15:5x (diagnosis): while stock at cost is over 140,000 only the A floor is bought, at the reduced floors, and no more
    than the floor lacks; every other line goes."""
    out = []
    for i in items:
        lack = int(floors.get(i["sku"], 0)) - int(have.get(i["sku"], 0))
        if i.get("tier") == "A" and lack > 0: out.append(dict(i, qty=min(int(i["qty"]), lack), want=min(int(i.get("want") or i["qty"]), lack)))
    return out


assert [(i["sku"], i["qty"]) for i in freeze_lines([{"sku": "rice5", "tier": "A", "qty": 2}, {"sku": "egg", "tier": "B", "qty": 1}, {"sku": "rice2", "tier": "A", "qty": 2}],
                                                   {"rice5": 3, "rice2": 3}, {"rice5": 4, "rice2": 3})] == [("rice5", 1)]


def stock_freeze(inv, was, hi=140000, lo=130000):
    if inv is None: return was
    return True if inv > hi else False if inv < lo else was


assert stock_freeze(158096, False) and stock_freeze(135000, True) and not stock_freeze(129000, True) and not stock_freeze(135000, False)


def replenish_cap(inv, sold_cost_hour, base=75000, line=100000, top=40000):
    """12-02 21:5x (diagnosis): at or over 100,000 of stock at cost a window may only put back what sold in an hour (at our
    cost) plus 10,000; under it the usual 75,000. 22:5x (diagnosis): the hour is the three-hour average, and 40,000 at most
    (22:24 102,593 -> 22:48 145k, the fourth swing: one busy hour's 97k opened the whole 75,000)."""
    if inv is None or inv < line: return base
    return int(min(base, sold_cost_hour + 10000, top))


assert replenish_cap(120000, 30000) == 40000 and replenish_cap(90000, 30000) == 75000 and replenish_cap(110000, 50000) == 40000
assert replenish_cap(110000, 20000) == 30000


def target_cap(inv, sold_cost_hour, target=115000, top=75000):
    """12-03 (owner '시험 후 켜', via diagnosis): one stock target instead of freeze + replenish cap. A window may spend what
    brings stock at cost back to 115,000 after the next hour's expected sales (the three-hour hourly average), 0 to 75,000;
    over 140,000 only the A floor, the stockout lines and the leads (target_freeze). Behind flags inventory_target."""
    if inv is None: return top
    return int(max(0, min(top, target - inv + sold_cost_hour)))


def target_freeze(inv, line=140000):
    return inv is not None and inv > line


assert target_cap(63000, 40000) == 75000 and target_cap(105000, 40000) == 50000 and target_cap(115000, 0) == 0   # 1, 2, 4
assert target_freeze(143000) and not target_freeze(139000) and target_cap(None, 0) == 75000                       # 3
# 5: money_stop sits above it and stops every line (its own assert, under money_stop)


def item_targets(rates, core, price, slow=0.15, dear=22000, hours=3):
    """12-03 (owner '추세 검사 해보고 안전 구간 확보 되, 재고 조금 더 적극적으로'): units to keep of each SKU = three hours of
    its 24-hour sales speed, at least 1; the core six always; a slow (< 0.15 an hour) dear (list >= 22,000) non-core SKU 0
    (씻어나온쌀 5kg 22,900 at 0.12 an hour held 68k). shortcut: the dear line is a price, not a margin; revisit if 된장 (21,500) moves.
    rates: {sku: units an hour}; price: {sku: list}."""
    out = {}
    for k in set(rates) | set(core):
        r = float(rates.get(k, 0))
        if k not in core and r < slow and float(price.get(k) or 0) >= dear: continue
        out[k] = max(1, -(-int(round(r * hours * 100)) // 100))
    return out


def market_targets(prices, catalog, no_buy, have_targets, min_n=5, top=10, skip=("사과", "가자미")):
    """12-03 (owner '물건 더 사', via diagnosis; behind flags range_expand): a SKU we have never sold still gets a target when
    the market settled it min_n+ times in six hours: 1 unit (n 5-14) or 2 (15+), at most `top` new SKUs, most sold first.
    Not on policy no_buy (쌈채소, 고구마스틱), not 사과 or 가자미 (owner). -> ({sku: target}, {sku: caps at break-even})"""
    out, caps = [], {}
    for k, g in (prices or {}).items():
        c = (catalog or {}).get(k) or {}
        n = sum(int((v or {}).get("n") or 0) for v in (g or {}).values())
        if k in have_targets or k in no_buy or n < min_n or c.get("kind") not in ("food", "goods") or any(w in str(c.get("name")) for w in skip): continue
        be = {gr: int(float(g[gr]["median"]) * REF * 0.99 - 210 - GAS_SHARE) for gr in ("A", "B") if (g.get(gr) or {}).get("median")}
        if not be: continue
        caps[k] = {gr: {"cap": v} for gr, v in be.items()}
        out.append((n, k))
    out = sorted(out, reverse=True)[:top]
    return {k: (2 if n >= 15 else 1) for n, k in out}, {k: caps[k] for _, k in out}


_mt, _mc = market_targets({"fish": {"B": {"median": 5582, "n": 23}}, "apple": {"B": {"median": 9000, "n": 30}}, "chip": {"B": {"median": 3795, "n": 8}},
                           "kal": {"B": {"median": 6014, "n": 5}}, "rare": {"B": {"median": 9000, "n": 3}}},
                          {"fish": {"kind": "food", "name": "자반고등어"}, "apple": {"kind": "food", "name": "부사 사과"}, "chip": {"kind": "food", "name": "고구마스틱"},
                           "kal": {"kind": "food", "name": "칼국수"}, "rare": {"kind": "food", "name": "x"}}, ["chip"], {})
assert _mt == {"fish": 2, "kal": 1} and _mc["fish"]["B"]["cap"] == int(5582 * REF * 0.99 - 210 - GAS_SHARE)   # n 23 our 0 -> 2; 사과, no_buy, n 3 -> none


def reserve_new(items, qmax, now, k=3):
    """12-03 15:4x (diagnosis): the 8 quotes went to core and older lines and the range_expand SKUs (칼국수, 연두부, 부추, 콩나물,
    고등어) never got one. Up to k of the first qmax places go to `range` lines, a different few each window (round robin by
    window); core SKUs at zero keep the front."""
    new = [i for i in items if i.get("range")]
    if not new or qmax <= 0: return items
    if any(i["sku"] in CORE6 and (i.get("zero") or int(i.get("want") or 0) > 0) for i in items): k = min(k, 2)   # 16:3x: a core SKU short keeps the third quote
    skus = list(dict.fromkeys(i["sku"] for i in new))
    w = int(now // 1200) % len(skus)
    pick = (skus[w:] + skus[:w])[:k]
    chosen = [next(i for i in new if i["sku"] == s) for s in pick]
    rest = [i for i in items if not any(i is c for c in chosen)]
    head = [i for i in rest[:qmax] if (i["sku"] in CORE6 or i.get("tier") == "A") and (i.get("zero") or int(i.get("want") or 0) > 0)][: max(0, qmax - len(chosen))]   # 20:1x: core under target too
    others = [i for i in rest if not any(i is h for h in head)]
    return head + chosen + others



APPLE = "G36ca7485"


def apple_ok(have, last_buy, sold_after, now, stop_hours=12):
    """12-04 (owner, via diagnosis: '이 제품이 팔리고 있다면 매입 검토해'; flag apple_trial): one 사과 2kg on the shelf at most; after a
    buy that has not sold in 12 hours, no more. -> True when a line may be made this window."""
    if int(have) > 0: return False
    return not (last_buy and not sold_after and now - last_buy > stop_hours * 3600)


assert apple_ok(0, None, False, 100) and not apple_ok(1, None, False, 100) and not apple_ok(0, 0.0 + 1, False, 1 + 13 * 3600) and apple_ok(0, 1, True, 1 + 13 * 3600)


def margin_cap(median):
    """12-04 11:1x (diagnosis): the dearest unit cost that still sells at the same grade's market median: our floor is
    (cost x 1.10 + 210 + gas) / 0.99, so cost <= (median x 0.99 - 210 - gas) / 1.10. Eggs B bought at 7,085 made a floor of
    ~8,084 against a B median of 7,619, and the quotes stopped selling."""
    return int((float(median) * 0.99 - 210 - GAS_SHARE) / 1.10)


def clamp_caps(caps, medians):
    """caps {grade: cap} held under margin_cap of the same grade's median where there is one."""
    return {g: (min(int(c), margin_cap(medians[g])) if medians.get(g) else int(c)) for g, c in caps.items()}


assert clamp_caps({"A": 8027, "B": 7085}, {"B": 7619, "A": 8633}) == {"A": margin_cap(8633), "B": margin_cap(7619)} and margin_cap(7619) < 7085
assert clamp_caps({"B": 5000}, {}) == {"B": 5000}
assert (margin_cap(7619) * 1.10 + 210 + GAS_SHARE) / 0.99 <= 7619 + 1        # golden rule: the cap's floor is at or under the median


def c_trial_cap(zero_runs, c_on_shelf, c_spent6, c_median, budget=8000, runs=2):
    """12-03 (owner 'Yes, start it', the agreed 새청무 C trial): after 새청무 had no A/B unit for `runs` windows running, one C unit,
    none while a C unit is on the shelf, at most `budget` in six hours and under what a C unit nets at the market's C median.
    -> the most one C unit may cost, or 0 (no trial this window)."""
    if zero_runs < runs or c_on_shelf >= 1 or not c_median: return 0
    cap = min(budget - c_spent6, int(float(c_median) * REF * 0.99 - 210 - GAS_SHARE))
    return int(cap) if cap > 0 else 0


assert c_trial_cap(2, 0, 0, 12500) == 8000 and c_trial_cap(1, 0, 0, 12500) == 0 and c_trial_cap(3, 1, 0, 12500) == 0
assert c_trial_cap(2, 0, 7181, 12500) == 819 and c_trial_cap(2, 0, 0, 5000) == int(5000 * REF * 0.99 - 210 - GAS_SHARE) and c_trial_cap(2, 0, 9000, 12500) == 0


def target_lacks(targets, have):
    """-> [(sku, lack, zero, ratio)] for every SKU under its target: none on the shelf first, then the biggest share missing."""
    out = [(k, t - int(have.get(k, 0)), int(have.get(k, 0)) <= 0, (t - int(have.get(k, 0))) / t) for k, t in targets.items() if t > int(have.get(k, 0))]
    return sorted(out, key=lambda x: (not x[2], -x[3], -targets[x[0]], x[0]))   # ties: the faster seller first


def target_line(inv, was, cash_round, hi=180000, lo_gap=15000, safe=300000, base=140000):
    """Freeze over 180,000 (released under 165,000); round cash under +300,000 puts the line back to 140,000. -> (freeze, line)"""
    line = hi if cash_round >= safe else base
    if inv is None: return was, line
    return (inv > line) or (was and inv > line - lo_gap), line


_tg = item_targets({"rice5": 1.58, "egg": 0.83, "rice2": 0.75, "chwi": 0.71, "yog": 0.38, "wash5": 0.12, "doen": 0.12}, {"rice5", "egg", "rice2", "chwi", "tofu"},
                   {"wash5": 22900, "doen": 21500})
assert _tg == {"rice5": 5, "egg": 3, "rice2": 3, "chwi": 3, "yog": 2, "doen": 1, "tofu": 1}            # 씻어나온쌀 0, 된장 1, 두부 (core) 1
_lk = target_lacks(_tg, {"rice5": 4, "rice2": 2, "wash5": 4})
assert [x[0] for x in _lk][:5] == ["chwi", "egg", "yog", "doen", "tofu"] and dict((x[0], x[1]) for x in _lk)["rice5"] == 1 and "wash5" not in dict((x[0], x[1]) for x in _lk)
assert target_line(170000, False, 676000) == (False, 180000) and target_line(181000, False, 676000)[0] and target_line(170000, True, 676000)[0] \
    and not target_line(160000, True, 676000)[0] and target_line(150000, False, 250000) == (True, 140000)


def core_room(now, until=1796288400):
    """12-03 owner ('일시적으로만'): the stockout lines' six hours are 50,000 until 12-03 18:00 KST, then 30,000 again."""
    return 50000 if now < until else 30000


assert core_room(1796288399) == 50000 and core_room(1796288400) == 30000

CORE6 = ("Gab7c8b3d", "G5c96ee78", "G159be1f8", "G02f9f99c", "G08f8a849", "G3c4127d8")
BANNED_WORDS = ("사과", "가자미", "우유")                  # owner: no apple, no flatfish, milk on hold (trial words never buy them)
CORE7 = CORE6 + ("G0746760c",)                            # 12-09 owner '승인': + 둥굴레차, for the safety stock
TOFU, TAIL_ASK_ONLY = "G5c96ee78", ("G00c60e91", "G0e81481b")   # 두부 (24 h shelf); UCC 코나, 떡볶이 (profit under gas)


def safety_min(sku, rate):
    """12-09 owner '승인': least A/B on the shelf of a core-7 SKU = one hour of its 24 h sales, rounded up; tofu at most 2."""
    if sku not in CORE7: return 0
    n = max(1, math.ceil(float(rate or 0) - 1e-9))
    return min(n, 2) if sku == TOFU else n


assert safety_min("G0746760c", 0.3) == 1 and safety_min("Gab7c8b3d", 1.6) == 2 and safety_min(TOFU, 3.2) == 2 and safety_min("x", 5) == 0   # 계란 두부 취나물 김치 새청무 쌀2kg
_ri = [{"sku": s, "zero": True} for s in ("Gab7c8b3d", "G159be1f8", "x1", "x2", "x3", "x4", "x5", "x6")] + [{"sku": s, "range": True} for s in ("n1", "n2", "n3", "n4")]
_ro = reserve_new(_ri, 8, 0)
assert [i["sku"] for i in _ro[:8]].count("n1") == 1 and sum(1 for i in _ro[:8] if i.get("range")) == 2 and [i["sku"] for i in _ro[:2]] == ["Gab7c8b3d", "G159be1f8"]   # core short: 2
assert [i["sku"] for i in reserve_new(_ri, 8, 1200)[:8] if i.get("range")] == ["n2", "n3"]               # next window, the next ones
_rf = [{"sku": s} for s in ("x1", "x2", "x3", "x4", "x5", "x6", "x7", "x8")] + [{"sku": s, "range": True} for s in ("n1", "n2", "n3", "n4")]
assert sum(1 for i in reserve_new(_rf, 8, 0)[:8] if i.get("range")) == 3                                  # no core short: 3
# 23:1x (diagnosis): a core item is a group; its SKU is the A/B one we sold most in 24 h, else the one we bought last, else the
# default. Only SKUs we already sold or bought are candidates (no new or look-alike product: 12-01 milk 24-pack).
CORE_GROUPS = {"Gab7c8b3d": lambda n: "계란" in n or "달걀" in n, "G5c96ee78": lambda n: "두부" in n, "G159be1f8": lambda n: "취나물" in n,
               "G02f9f99c": lambda n: "김치" in n, "G08f8a849": lambda n: "새청무" in n, "G3c4127d8": lambda n: "쌀" in n and "2kg" in n.lower()}


def core_pick(default, match, names, sold, ours, now):
    """sold: cash_state rows [ts, sku, grade, net]; ours: market_state ours {sku: {last_buy}}; names: {sku: name}."""
    n = {}
    for ts, sku, grade, *_ in sold:
        if ts > now - 86400 and grade in ("A", "B") and match(str(names.get(sku, ""))): n[sku] = n.get(sku, 0) + 1
    if n: return max(n, key=lambda k: (n[k], k == default))
    last = [(o.get("last_buy") or 0, k) for k, o in ours.items() if match(str(names.get(k, ""))) and o.get("last_buy")]
    return max(last)[1] if last else default


_nm = {"e1": "특란 30구", "e2": "계란 10구", "e3": "달걀 15구", "t": "부침두부"}
assert core_pick("e2", CORE_GROUPS["Gab7c8b3d"], _nm, [[99, "e3", "B", 1], [99, "e3", "A", 1], [99, "e2", "B", 1], [99, "e2", "C", 1]], {}, 100) == "e3"
assert core_pick("e2", CORE_GROUPS["Gab7c8b3d"], _nm, [], {"e3": {"last_buy": 5}, "e2": {"last_buy": 9}, "t": {"last_buy": 99}}, 100) == "e2"
assert core_pick("t", CORE_GROUPS["G5c96ee78"], _nm, [], {}, 100) == "t"


def core_line(sku, name, list_price, cap_state):
    """A line for a core SKU that has no candidate line this window (or no judgment, like tofu): its caps from caps_state (the
    24-hour formula), the B band up to the B cap. None when there is no cap to buy by."""
    c = {g: int(((cap_state or {}).get(g) or {}).get("cap") or 0) for g in ("A", "B")}
    if c["B"] <= 0 or not list_price or int(list_price * C_UNDER) >= c["B"]: return None
    return {"sku": sku, "name": name, "qty": 1, "want": 1, "tier": None, "bands": [[int(list_price * C_UNDER), c["B"]]] + ([[c["B"] + 1, c["A"]]] if c["A"] > c["B"] else []),
            "caps": c, "max_unit_cost": max(c.values()), "min_b_hours": 2, "no_hold": True, "top_up": True, "why": "13주차 1) 품절 방지: 후보 줄 없음"}


assert core_line("t", "두부", 5200, {"B": {"cap": 2585}, "A": {"cap": 3176}})["bands"] == [[2314, 2585], [2586, 3176]]
assert core_line("t", "두부", 5200, {}) is None


def quote_limit(root, now, base=8, more=12):   # 12-05 07:4x (diagnosis, owner standing '바로 시행'): 10 -> 12, ~90 s a window
    """12-03 (owner via diagnosis '신청을 더 많이 하는 방향'): 10 quotes a window; a 429 in the last 24 hours (supply logs
    '견적 429') puts it back to the policy's 8 (11-30: 9 of 17 tries were 429 at 17 a window)."""
    # 12-04 20:4x (owner '지시해', via diagnosis): every window's first try logs '견적 429' and the 10 s retry gets it, so that line
    # held the limit at 8 for good. Only a 429 that survived the retry ('견적 실패 429') puts it back to 8 for 24 hours.
    try:
        for l in reversed((Path(root) / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-4000:]):
            if '견적 실패 429' in l and now - float(json.loads(l).get("ts") or 0) < 86400: return base
    except (OSError, ValueError): pass
    return more


RETRY2 = ("Gab7c8b3d", "G08f8a849", "G159be1f8")   # supply v26/v27: eggs, 새청무, 취나물


STEP_SKUS = ("G08f8a849", "Gab7c8b3d", "G3c4127d8", "G159be1f8", "G02f9f99c", "G5c96ee78")


def step_extra(rows, step, since):
    """What the step's marked buys paid over the old caps (supply v34 marks them with cap_step and old_caps)."""
    x = 0.0
    for r in rows:
        if r.get("status") == "bought" and r.get("cap_step") == step and float(r.get("ts") or 0) >= since and r.get("old_caps"):
            gs = r.get("grades") or r.get("quote_grades") or []
            old = sum(float(r["old_caps"].get(g, 0)) for g in gs) if len(gs) == int(r.get("qty") or 1) else max(r["old_caps"].values()) * int(r.get("qty") or 1)
            x += max(0.0, float(r.get("credits") or 0) - old)
    return x


def cap_factor(state, rows, frozen):
    """12-05 15:4x (owner '네, 시작', diagnosis's step test): the six SKUs' buy caps x1.03, x1.06, x1.10, six windows a step.
    hq/cap_step.json {step, factor, since, budget}; the factor drops to 1.0 when the stock freeze is on or the step's marked buys
    paid 10,000 over the old caps. Steps move by hand (the hourly loop) after their checks. -> (step, factor, extra)"""
    if not state or not state.get("step"): return 0, 1.0, 0
    n, f, since = int(state["step"]), float(state.get("factor") or 1.0), float(state.get("since") or 0)
    extra = step_extra(rows, n, since)
    if frozen or extra >= float(state.get("budget") or 10000): return n, 1.0, int(extra)
    return n, f, int(extra)


_rows = [{"status": "bought", "cap_step": 1, "ts": 5, "old_caps": {"B": 7305, "A": 8000}, "grades": ["B"], "qty": 1, "credits": 7500},
         {"status": "bought", "cap_step": 1, "ts": 5, "old_caps": {"B": 100}, "grades": ["B", "B"], "qty": 2, "credits": 10300}]
assert step_extra(_rows, 1, 0) == 195 + 10100 and cap_factor({"step": 1, "factor": 1.03, "since": 0}, _rows[:1], False) == (1, 1.03, 195)
assert cap_factor({"step": 1, "factor": 1.03, "since": 0}, _rows, False)[1] == 1.0 and cap_factor({"step": 1, "factor": 1.03}, [], True)[1] == 1.0


def bundle_size(sold6, want, inv, big_inv=160000, shelf_h=None):
    """12-05 17:0x (owner '잘 팔리는 물건은 3개나, 4개씩 물어', via diagnosis): 6 h sales 8+ -> 4, 5-7 -> 3, 2-4 -> 2, else 1; one step
    smaller while the bundle passes the target by more than 2; over 160,000 of stock, 2 at most."""
    # 12-09 owner '승인' ('둘 다 적용', via diagnosis: gas 85k a day, 20% of profit): two hours of sales, 1-4; shelf life 48 h
    # or less at most 2 (두부 24 h, 감귤 48 h), 96 h or less at most 3 (계란, 요거트)
    n = min(4, max(1, int(sold6 / 6 * 2 + 0.5)))
    if shelf_h is not None: n = min(n, 2 if shelf_h <= 48 else 3 if shelf_h <= 96 else 4)
    if inv is not None and inv > big_inv: n = min(n, 2)
    while n > 2 and want is not None and n - int(want) > 2: n -= 1
    return n


assert [bundle_size(s, 9, 100000) for s in (12, 9, 5, 2)] == [4, 3, 2, 1] and bundle_size(12, 1, 100000) == 3 and bundle_size(12, 9, 170000) == 2
assert bundle_size(12, 9, 100000, shelf_h=24) == 2 and bundle_size(12, 9, 100000, shelf_h=96) == 3 and bundle_size(12, 9, 100000, shelf_h=720) == 4


def b_cap_up(items, judgment, med_of, sheet=None, pct=0.04, sold_min=4):
    """12-09 owner '승인' (매출 확대안): B cap +4% on SKUs that sold 4+ in 6 h, never above the cost that still leaves 10% after
    fees at the market median (the max_unit_cost rule). The A cap is unchanged."""
    out = []
    for i in items:
        c, med = dict(i.get("caps") or {}), med_of.get(i["sku"])
        now_b = (((sheet or {}).get(i["sku"]) or {}).get("B") or {}).get("median")   # 12-09 14:5x (diagnosis): a falling market (취나물 3,662 -> 2,392) is not followed by the window median
        if med and now_b: med = min(med, float(now_b))
        s6 = int((judgment.get(i["sku"]) or {}).get("sold_6h") or 0)
        if s6 >= sold_min and c.get("B") and med:
            bound = int((med * REF * 0.99 - 210 - GAS_SHARE) / 1.10)
            nb = max(int(c["B"]), min(int(c["B"] * (1 + pct)), bound))
            if nb > int(c["B"]): c["B"] = nb; i = dict(i, caps=c, max_unit_cost=max(int(i.get("max_unit_cost") or 0), max(c.values())), b_cap_up=True)
        out.append(i)
    return out


_bu = b_cap_up([{"sku": "e", "caps": {"B": 7000, "A": 9000}, "max_unit_cost": 9000}, {"sku": "s", "caps": {"B": 7000}}, {"sku": "t", "caps": {"B": 7000}}],
               {"e": {"sold_6h": 5}, "s": {"sold_6h": 3}, "t": {"sold_6h": 6}}, {"e": 9000, "s": 9000, "t": 8000})
assert b_cap_up([{"sku": "e", "caps": {"B": 7000}}], {"e": {"sold_6h": 5}}, {"e": 9000}, {"e": {"B": {"median": 8000}}})[0]["caps"] == {"B": 7000}   # now 8,000: bound 6,992, no raise
assert _bu[0]["caps"] == {"B": 7280, "A": 9000} and _bu[1]["caps"] == {"B": 7000} and _bu[2]["caps"] == {"B": 7000}   # t: 10% bound 6,998 < 7,000, unchanged


def b_cap_market(items, judgment, sheet):
    """12-09 owner '승인' in the ops window ('낮춰', via diagnosis): the B buy cap never above what leaves cost + fees + 10% at
    the market's current B median (data/prices.json), the owner's stockout break-even caps included, push or not. A core SKU
    with no A/B on the shelf may go to break-even at that median (margin 0), so it never sits empty. The A cap is unchanged."""
    out = []
    for i in items:
        c = dict(i.get("caps") or {})
        now_b = (((sheet or {}).get(i["sku"]) or {}).get("B") or {}).get("median")
        if c.get("B") and now_b:
            net = float(now_b) * REF * 0.99 - 210 - GAS_SHARE
            empty_core = i["sku"] in CORE6 and int((judgment.get(i["sku"]) or {}).get("ab_on_shelf") or 0) == 0
            lim = int(net if empty_core else net / 1.10)
            if 0 < lim < int(c["B"]):
                c["B"] = lim; i = dict(i, caps=c, max_unit_cost=max(c.values()), b_cap_market=True)
        out.append(i)
    return out


_bm = b_cap_market([{"sku": "x", "caps": {"B": 9000, "A": 11000}}, {"sku": "Gab7c8b3d", "caps": {"B": 9000}}, {"sku": "y", "caps": {"B": 5000}}],
                   {"Gab7c8b3d": {"ab_on_shelf": 0}}, {"x": {"B": {"median": 8000}}, "Gab7c8b3d": {"B": {"median": 8000}}, "y": {"B": {"median": 8000}}})
assert _bm[0]["caps"]["B"] == int((8000 * REF * 0.99 - 313) / 1.10) < 9000 and _bm[0]["caps"]["A"] == 11000 and _bm[0]["max_unit_cost"] == 11000   # market fell: under the original cap
assert _bm[1]["caps"]["B"] == int(8000 * REF * 0.99 - 313) and _bm[2]["caps"]["B"] == 5000                     # empty core: break-even; never raised


def qty2_default(items, judgment, sold_min=2, inv=None, big_inv=160000, shelf=None):
    """12-05 16:5x (owner '재고 음따', via diagnosis): in 10 h a qty-1 quote bought 0.36 units, a qty-2 quote 0.80. A SKU that sold
    2+ in 6 h gets one bundle line (bundle_size: 2-4) instead of its qty-1 / qty-2 lines; trials (apple, c_ok, why ...시험) keep
    qty 1. The caps and the C refusal are the supply tool's as before."""
    out, done = [], set()
    for i in items:
        k = i["sku"]
        trial = i.get("c_ok") or "시험" in str(i.get("why") or "") or k == APPLE
        s6 = int((judgment.get(k) or {}).get("sold_6h") or 0)
        if trial or s6 < sold_min: out.append(i); continue
        if k in done: continue
        out.append(dict(i, qty=bundle_size(s6, i.get("want"), inv, big_inv, (shelf or {}).get(k)), second=True)); done.add(k)
        # 12-12 00:5x (diagnosis): A/B eggs at 0 for 2 h 23 m (21:16-23:39), 5 visits without; hot_pair's second egg line was
        # merged away here. Eggs with at most one A/B on the shelf keep a second line (qty <= 2) right after; caps and C refusal unchanged.
        if k == EGG2 and int((judgment.get(k) or {}).get("ab_on_shelf") or 0) <= 1:
            out.append(dict(i, qty=min(2, int(out[-1]["qty"])), second=True, pair=True, egg2=True))
    return out


EGG2 = "Gab7c8b3d"
_e2 = qty2_default([{"sku": EGG2, "qty": 1, "want": 6}, {"sku": EGG2, "qty": 2, "pair": True}], {EGG2: {"sold_6h": 11, "ab_on_shelf": 1}})
assert [(i["sku"], i.get("egg2", False)) for i in _e2] == [(EGG2, False), (EGG2, True)] and _e2[1]["qty"] <= 2, _e2
assert len(qty2_default([{"sku": EGG2, "qty": 1, "want": 6}], {EGG2: {"sold_6h": 11, "ab_on_shelf": 2}})) == 1
_q2 = qty2_default([{"sku": "e", "qty": 1, "want": 9}, {"sku": "e", "qty": 2, "pair": True}, {"sku": "x", "qty": 1}, {"sku": APPLE, "qty": 1}],
                   {"e": {"sold_6h": 6}, "x": {"sold_6h": 1}, APPLE: {"sold_6h": 5}})
assert [(i["sku"], i["qty"]) for i in _q2] == [("e", 2), ("x", 1), (APPLE, 1)]


def line_room(line, inv, floor=15000):
    """12-06 04:3x: 03:44 bought 9 units (47,635) at ~166k of stock and the shelf stood at 213,662, 33k over the 180k line; a
    window could still spend 75,000 right under the line. A window now spends at most what is left to the line, never under
    15,000 (the A floor lines the freeze keeps); with no line or no stock count, no limit from here."""
    if line is None or inv is None: return 10 ** 9
    return int(max(floor, line - inv))


assert line_room(180000, 166000) == 15000 and line_room(180000, 120000) == 60000 and line_room(180000, 213662) == 15000 and line_room(None, 1) == 10 ** 9


def low_yield(rows, judgment, core=CORE6):
    """12-05 13:3x (owner '재고 확보 방안 마련해', via diagnosis): 6 h of quotes on a non-core line that bought 2 or fewer units and
    was refused (over cap or C) at least three times and twice as often as it bought. Its quote goes to lines that do buy.
    A line with nothing on the shelf that sold 3+ in 6 h stays. rows: quote_rows(root, now, 6)."""
    b, n = {}, {}
    for r in rows:
        k = r.get("sku")
        if r.get("status") == "bought": b[k] = b.get(k, 0) + int(r.get("qty") or 1)
        elif r.get("skipped") in ("단가 상한 초과", "C 견적"): n[k] = n.get(k, 0) + 1
    keep = lambda k: int((judgment.get(k) or {}).get("ab_on_shelf") or 0) == 0 and int((judgment.get(k) or {}).get("sold_6h") or 0) >= 3
    # 12-06 01:1x: 둥굴레차 (market 50 sales in 6 h) was dropped here; QUOTE_KEEP (12-03: never rested) holds for this rule too
    return {k for k, x in n.items() if k not in core and k not in globals().get("QUOTE_KEEP", ()) and b.get(k, 0) <= 2 and x >= 3 and x >= 2 * b.get(k, 0) and not keep(k)}


_ly = [{"sku": "w", "skipped": "단가 상한 초과"}] * 3 + [{"sku": "y", "skipped": "C 견적"}] * 4 + [{"sku": "y", "status": "bought", "qty": 2}] + [{"sku": "s", "skipped": "C 견적"}] * 3
assert low_yield(_ly, {"s": {"ab_on_shelf": 0, "sold_6h": 4}}) == {"w", "y"}


def hot_pair(items, judgment, sold_min=10, ab_max=1):
    """12-05 08:1x (diagnosis, owner standing '바로 시행'): 20 sold an hour in the morning against 1-8 bought a window. A SKU that
    sold 10+ in 6 h with at most one A/B on the shelf gets two lines from the start, qty 1 then qty 2 (a different qty is a new
    draw), when it still wants 3; both are marked second so supply does not add its own second quote. Other lines move back."""
    hot = {k for k, j in judgment.items() if int(j.get("sold_6h") or 0) >= sold_min and int(j.get("ab_on_shelf") or 0) <= ab_max}
    out, done = [], set()
    for i in items:
        k = i["sku"]
        if k not in hot or int(i.get("want") or 0) < 3: out.append(i); continue
        if k in done: continue
        out += [dict(i, qty=1, second=True), dict(i, qty=2, second=True, pair=True)]; done.add(k)
    return out


_hp = hot_pair([{"sku": "e", "qty": 1, "want": 4}, {"sku": "e", "qty": 1, "want": 4}, {"sku": "x", "qty": 1, "want": 4}, {"sku": "c", "qty": 1, "want": 2}],
               {"e": {"sold_6h": 13, "ab_on_shelf": 0}, "x": {"sold_6h": 3}, "c": {"sold_6h": 12, "ab_on_shelf": 0}})
assert [(i["sku"], i["qty"]) for i in _hp] == [("e", 1), ("e", 2), ("x", 1), ("c", 1)] and _hp[0]["second"] and "second" not in _hp[2]


def retry_room(items, judgment, qmax, base=8):
    """12-04 20:4x: the quotes over the base 8 are kept for supply's second quote of an empty egg, 새청무 or 취나물 line (A/B 0 on
    the shelf), at most two; with none empty the plan uses them all. -> how many plan lines to hold back."""
    empty = [i for i in items if i["sku"] in RETRY2 and int((judgment.get(i["sku"]) or {}).get("ab_on_shelf") or 0) == 0]
    return min(max(0, qmax - base), len({i["sku"] for i in empty}))


assert retry_room([{"sku": "Gab7c8b3d"}, {"sku": "G159be1f8"}, {"sku": "x"}], {}, 10) == 2 and retry_room([{"sku": "x"}], {}, 10) == 0
assert retry_room([{"sku": "Gab7c8b3d"}], {"Gab7c8b3d": {"ab_on_shelf": 1}}, 10) == 0 and retry_room([{"sku": "Gab7c8b3d"}], {}, 8) == 0


QUOTED = ("bought", "단가 상한 초과", "C 견적", "B 경계 견적")
QUOTE_KEEP = ("G0746760c",)   # 12-03 16:3x: 둥굴레 rested an hour while four customers asked for it; never rested


def quote_rows(root, now, hours=24):
    """Our supply rows that answered a quote (bought, or refused on its price or grade), oldest first; 429 and holds are not quotes."""
    out = []
    try:
        for l in (Path(root) / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-6000:]:
            if '"supply"' not in l: continue
            r = json.loads(l)
            if r.get("type") == "supply" and now - float(r.get("ts") or 0) < hours * 3600 and (r.get("status") == "bought" or r.get("skipped") in QUOTED[1:]): out.append(r)
    except (OSError, ValueError): pass
    return out


def quote_order(items, rows, have, now, core=None, gap=3600, lead=()):
    """12-03 (diagnosis, owner '늘려' only where it works): a non-core SKU whose last three quotes were all over its cap, the
    last within the hour, gets no quote (씻어나온쌀 B at 10,890-13,703 against 6,023, every window); the rest go core SKUs
    with none on the shelf first, then by our 24-hour fill rate (bought / quoted). -> (items, dropped skus)"""
    core, by = set(core or CORE6), {}
    for r in rows: by.setdefault(r["sku"], []).append(r)
    drop = {k for k, v in by.items() if k not in core and k not in QUOTE_KEEP and len(v) >= 3 and all(x.get("skipped") == "단가 상한 초과" for x in v[-3:]) and now - float(v[-1].get("ts") or 0) < gap}
    # 12-04 01:2x: 시금치 and 고등어 (range_expand) took 13-16 quotes in six hours and bought none, refused for C and for price in turn;
    # a new SKU refused three times running, for any reason, rests an hour too, and its quotes go to the core
    new_skus = {i["sku"] for i in items if i.get("range")}
    drop |= {k for k, v in by.items() if k in new_skus and len(v) >= 3 and all(x.get("status") != "bought" for x in v[-3:]) and now - float(v[-1].get("ts") or 0) < gap}
    rate = {k: sum(x.get("status") == "bought" for x in v) / len(v) for k, v in by.items()}
    keep = [i for i in items if i["sku"] not in drop]
    # 12-03 (owner '시험 후 켜'): core at zero, then the leads, then the A tier, then the rest by fill rate
    # 20:1x (diagnosis): eggs and rice 2kg (sold fastest, on the shelf but under target) lost the quote limit to new SKUs at zero.
    # core at zero, then core under target, then leads, then new SKUs, then the rest
    first = lambda i: i["sku"] in core or i.get("tier") == "A"     # 21:2x: A-tier SKUs (coffee, 삼겹살) at zero lost the limit to new SKUs
    keep.sort(key=lambda i: (0 if first(i) and int(have.get(i["sku"], 0)) <= 0 else 1 if first(i) and int(i.get("want") or 0) > 0
                             else 2 if i["sku"] in lead else 3 if i.get("range") or i.get("zero") else 4,
                             0 if i["sku"] in core else 1, -int(i.get("want") or 0),   # 16:3x: among the empty, core first, the biggest shortfall first
                             -float(i.get("lack_ratio") or 0), 0 if i.get("tier") == "A" else 1, -rate.get(i["sku"], 0.5)))
    return keep, sorted(drop)


_R = [{"sku": "w", "skipped": "단가 상한 초과", "ts": 100}] * 3 + [{"sku": "k", "status": "bought", "ts": 100}, {"sku": "k", "skipped": "C 견적", "ts": 100}, {"sku": "y", "status": "bought", "ts": 100}]
_o, _d = quote_order([{"sku": "w"}, {"sku": "y"}, {"sku": "k"}, {"sku": "egg"}], _R, {"egg": 0}, 200, core={"egg"})
assert [i["sku"] for i in _o] == ["egg", "y", "k"] and _d == ["w"]          # core at 0 first, then 1.0 before 0.5; w dropped
assert quote_order([{"sku": "w"}], _R, {}, 100 + 3601, core=set())[1] == []   # an hour on, w is quoted again


def repeat_leads(visits, skus, ours, now, min_sold=3, hours=24):
    """12-03 (diagnosis, 박성환-3b2f asked for 다담 된장 at 07:51, 08:11 and 10:10 and was told '다음 도매 창에 들여오고'):
    an SKU we have sold min_sold+ times whose family one customer named twice or more in a day. Only SKUs we already carry
    (no look-alikes). visits: visit rows; skus: product_dict skus; ours: market_state ours. -> {sku: customer}"""
    mine = {k: [f for f in (skus.get(k) or {}).get("families") or [] if len(f) >= 2] for k, o in ours.items() if int(o.get("sold") or 0) >= min_sold}
    asks = {}
    for v in visits:
        if now - float(v.get("ts") or 0) > hours * 3600 or not v.get("from"): continue
        t = str(v.get("text") or "")
        for k, fams in mine.items():
            if any(f in t for f in fams): asks.setdefault((k, v["from"]), set()).add(int(v["ts"]) // 600)   # one ask per 10 minutes
    return {k: who for (k, who), n in asks.items() if len(n) >= 2}


assert repeat_leads([{"from": "p", "ts": 100, "text": "된장 있나요"}, {"from": "p", "ts": 2000, "text": "다담 된장 찾소"}, {"from": "q", "ts": 100, "text": "된장"}],
                    {"d": {"families": ["된장", "청국장"]}, "g": {"families": ["감귤"]}}, {"d": {"sold": 22}, "g": {"sold": 9}}, 3000) == {"d": "p"}
assert repeat_leads([{"from": "p", "ts": 100, "text": "된장"}, {"from": "p", "ts": 200, "text": "된장"}], {"d": {"families": ["된장"]}}, {"d": {"sold": 22}}, 300) == {}   # same ten minutes: one ask


def one_unit_core(items, core=None, n_max=2):
    """A core-six line of n units becomes up to n_max one-unit lines (want kept): with C at about half the draws, a pair is
    refused whole three times in four. The market repeats a quote for the same SKU and qty for 120 s, so the second line
    gets a new draw only after the first is bought."""
    core, out = set(core or CORE6), []
    for i in items:
        if i["sku"] in core and int(i.get("qty") or 1) > 1:
            out += [dict(i, qty=1) for _ in range(min(n_max, int(i["qty"])))]
        else: out.append(i)
    return out


assert [(x["sku"], x["qty"]) for x in one_unit_core([{"sku": "r", "qty": 2, "want": 2}, {"sku": "w", "qty": 2}], core={"r"})] == [("r", 1), ("r", 1), ("w", 2)]


def core_min(sold24):
    """13주차 1): the least A/B units a core SKU keeps: two hours of its 24-hour sales speed, never under 1."""
    return max(1, -(-int(sold24) * 2 // 24))


def core_lines(items, kept, have, mins, room, line_max=2, blocked=None):
    """13주차 1) (owner '6개 모두 수행'): the stockout rule, which replaces the 19:5x exception for eggs, 취나물 and kimchi. A core
    SKU under its minimum gets a line for what it lacks (at most line_max units), at the B cap, paid from 30,000 in six hours
    (room), ahead of everything but the A floor; a line already kept for it is raised, not doubled. Returns (kept, room, planned)."""
    kept, planned = list(kept), 0
    for i in items:
        sku = i["sku"]
        if sku not in mins: continue
        lack = min(line_max, int(mins[sku]) - int(have.get(sku, 0)))
        cb = int((i.get("caps") or {}).get("B") or 0)
        old = next((k for k in kept if k["sku"] == sku), None)
        if lack <= 0 or cb <= 0 or (old and int(old["qty"]) >= lack): continue
        n = min(lack, int(room // cb))
        if n <= 0:
            if blocked is not None and sku not in blocked: blocked.append(sku)   # 23:4x: stopped by the 30,000 in six hours
            continue
        # 12-03 09:2x: the line kept only the B cap for both grades; an A egg at 7,388 (A break-even 7,810) was refused against 6,878
        ca = max(cb, int((i.get("caps") or {}).get("A") or 0))
        kept = [k for k in kept if k["sku"] != sku] + [dict(i, qty=n, want=n, caps={"A": ca, "B": cb}, max_unit_cost=ca, stockout_exception=True, rank=0.5)]
        room -= n * cb; planned += n * cb
    return kept, room, planned


_it = [{"sku": "egg", "qty": 3, "caps": {"B": 6000}}, {"sku": "rice", "qty": 2, "caps": {"B": 9000}}, {"sku": "x", "qty": 1, "caps": {"B": 1000}}]
_k, _r, _p = core_lines(_it, [], {"egg": 0, "rice": 5}, {"egg": 2, "rice": 3}, 30000)
assert [(k["sku"], k["qty"]) for k in _k] == [("egg", 2)] and _r == 18000 and _p == 12000          # an empty core SKU gets a line, a full one none
_k, _r, _p = core_lines(_it + [core_line("chwi", "취나물", 4500, {"B": {"cap": 2004}})], [], {"chwi": 1}, {"chwi": 2}, 30000)
assert [(k["sku"], k["qty"]) for k in _k] == [("chwi", 1)]                                      # 23:1x: 1 on the shelf, min 2, no candidate line
_k, _r, _p = core_lines([core_line("tofu", "두부", 5200, {"B": {"cap": 2585}})], [], {}, {"tofu": 1}, 30000)
assert [(k["sku"], k["qty"]) for k in _k] == [("tofu", 1)]                                      # tofu at 0, no judgment
_k, _r, _p = core_lines(_it, [], {"egg": 0}, {"egg": 2}, 7000)
assert [(k["sku"], k["qty"]) for k in _k] == [("egg", 1)] and _r == 1000                           # the 30,000 in six hours is the stop
_k, _r, _p = core_lines([{"sku": "egg", "qty": 1, "caps": {"B": 6878, "A": 8028}}], [], {"egg": 0}, {"egg": 1}, 30000)
assert _k[0]["caps"] == {"A": 8028, "B": 6878} and _r == 30000 - 6878                           # the A cap stays; the room is spent at the B cap
_b = []
assert core_lines(_it, [], {"egg": 0}, {"egg": 2}, 5000, blocked=_b)[0] == [] and _b == ["egg"]


FLAG_SAFE = {"mixed_quote_sum": False, "freeze": True, "stockout_exception": False, "bulk_confirm_first": True, "inventory_target": False, "range_expand": False,
             "c_trial_rice5": False, "apple_trial": False}


def load_flags(path):
    """hq/flags.json (13주차, owner '6개 모두 수행하되 …'): on/off without a reinstall. Missing, broken or an unknown value ->
    the safe side: the freeze on, the mixed-grade sum and the stockout exception off, confirm-first as it was (on)."""
    try: f = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError): f = {}
    return {k: (f[k] if isinstance(f, dict) and isinstance(f.get(k), bool) else v) for k, v in FLAG_SAFE.items()}


assert load_flags("/nonexistent/flags.json") == FLAG_SAFE


def money_stop(items, cash_why):
    """The round's cash under its line (median of 70 minutes, the boost guard's number) stops every line, the A floor too
    (diagnosis 12-01: the tiers' cut must not come before the cash stop). No metrics is not a stop: the window would starve."""
    return [] if str(cash_why).startswith("cash_round") else items


_T = {"A": {"skus": ["rice5"], "floor": {"rice5": 4}, "floor_default": 3}, "B": {"skus": ["egg"]}, "C": {"skus": ["fish"], "max_units": 2, "min_sold_6h": 2}}
assert tier_of(_T, "egg", {"egg": 3}) == "C" and tier_of(_T, "rice5", {}) == "A" and tier_of(_T, "x", {}) is None
assert tier_target(_T, "A", "rice5", 5, 2) == 4 and tier_target(_T, "A", "rice5", 12, 2) == 9 and tier_target(_T, "B", "egg", 9, 4) == 4 and tier_target(_T, "C", "fish", 1, 1) == 0
_L = [dict(sku=k, rank=line_rank(t, h, f, x)) for k, t, h, f, x in [("fish", "C", 0, 3, False), ("egg", "B", 0, 3, False), ("water", "A", 3, 3, True), ("rice5", "A", 0, 4, False)]]
assert [i["sku"] for i in sorted(_L, key=lambda i: i["rank"])][0] == "rice5"            # 새청무 with no A/B unit is the first line
assert money_stop(_L, "cash_round -60000 (median of 3)") == [] and money_stop(_L, "no metrics") == _L   # cash stop: the A floor line goes too
assert [i["sku"] for i in cash_cut(_L, 0.95, _T)] == ["egg", "rice5"] and [i["sku"] for i in cash_cut(_L, 1.1, _T)] == ["rice5"]   # C goes first


QUOTE_MAX = 2


def quote_size(items, n=QUOTE_MAX):
    """12-10 07:5x (diagnosis: stock 96k -> 50k in 40 min): six hours of quotes, C drawn on 31% of units, and one C refuses the
    whole quote: A/B units a quote were 0.73 at qty 1, 1.05 at 2, 0.93 at 3, 0.55 at 4. A line is quoted at two units at most."""
    return [dict(i, qty=n, want=i.get("want", i["qty"])) if int(i.get("qty") or 0) > n else i for i in items]


assert [i["qty"] for i in quote_size([{"sku": "a", "qty": 4}, {"sku": "b", "qty": 1}, {"sku": "c", "qty": 2}])] == [2, 1, 2] and quote_size([{"sku": "a", "qty": 4}])[0]["want"] == 4


TAIL_INV_MAX, TAIL_GOODS = 90000, ("청소/생활잡화", "주방용품", "건강용품")   # 12-10 23:2x diagnosis: 50k -> 90k (back to 50k if tail 6h sales < 10% of tail cost)


_norm = lambda x: "".join(ch for ch in str(x) if ch not in " []()/")


def exact_asks(visits, catalog, now, min_len=6):
    """12-10 23:0x (diagnosis): {sku: visits in 24 h whose missing phrase names that one catalog product exactly}: the phrase,
    spaces and brackets dropped, 6+ letters, inside exactly one catalog name. Look-alikes (two or more names) count for none."""
    names = [(k, _norm((v or {}).get("name"))) for k, v in (catalog or {}).items()]
    n = {}
    for x in visits:
        if x.get("ts", 0) < now - 86400: continue
        hit = set()
        for ph in x.get("missing") or []:
            q = _norm(ph)
            m = [k for k, nm in names if len(q) >= min_len and q in nm] if len(q) >= min_len else []
            if len(m) == 1: hit.add(m[0])
        for k in hit: n[k] = n.get(k, 0) + 1
    return n


_ec = {"g1": {"name": "아텔라 옥수수 크래커 228g x 2팩(24개입)"}, "g2": {"name": "[신라명과] 단팥빵 90g"}, "g3": {"name": "[신라명과]오리진 단팥빵 47g"}}
assert exact_asks([{"ts": 1, "missing": ["아텔라 옥수수 크래커 228g x 2팩", "단팥빵"]}, {"ts": 2, "missing": ["신라명과 단팥빵"]}], _ec, 100) == {"g1": 1, "g2": 1}


def tail_lines(sales24, ours, catalog, stock, sheet, no_buy, tail_cost, min_mkt=3, asked=None, min_asks=2):
    """12-10 19:3x (diagnosis, under the owner's standing delegation): the shelf fell to 6 kinds. A tail SKU (not CORE7, not
    ask-only, not no_buy or 사과·가자미·우유) the market sold 2+ times in 24 h and we have sold before, not on the shelf now:
    one unit, A/B at caps net/1.10 of the market's six-hour median of that grade (no price, no buy), shelf life 96 h+ and B
    units with 72 h left at least. Backup lines only: supply quotes them in what is left after the core. None once the tail
    stock passes 50k at cost."""
    if tail_cost > TAIL_INV_MAX: return []
    n = {}
    for x in sales24: n[x["sku"]] = n.get(x["sku"], 0) + 1
    out = []
    for k, cnt in sorted(n.items(), key=lambda kv: -kv[1]):
        c = (catalog or {}).get(k) or {}
        name, sh = str(c.get("name") or ""), c.get("shelf_hours")
        if cnt < min_mkt or k in CORE7 or k in TAIL_ASK_ONLY or k in no_buy or any(b in name for b in BANNED_WORDS): continue
        if int(stock.get(k, 0)) > 0: continue   # 12-10 23:2x diagnosis: market 3+ in 24 h is enough (sold-here / asked-twice gate dropped; asked kept for the log)
        if c.get("kind") != "food" and not str(c.get("category") or "").startswith(TAIL_GOODS): continue
        if sh and float(sh) < 96: continue
        caps = {g: int((float(m) * REF * 0.99 - 210 - GAS_SHARE) / 1.10) for g in ("A", "B")
                for m in [(((sheet.get(k) or {}).get(g)) or {}).get("median")] if m}
        caps = {g: v for g, v in caps.items() if v > 0}
        if not caps: continue
        out.append({"sku": k, "name": c.get("name"), "qty": 1, "want": 1, "tier": None, "caps": caps, "max_unit_cost": max(caps.values()),
                    "min_b_hours": max(4, int(72 - 0.45 * float(sh))) if sh else 4, "no_hold": True, "top_up": False, "tail": True,
                    "why": "12-10 점검 승인: 꼬리 품목 1개(남는 견적)"})
    return out


_tc = {"t1": {"name": "고등어", "kind": "food", "shelf_hours": 168}, "t2": {"name": "사과 2kg", "kind": "food", "shelf_hours": 300},
       "t3": {"name": "세제", "kind": "goods", "category": "청소/생활잡화>세제"}, "t4": {"name": "의자", "kind": "goods", "category": "가구/침구"},
       "t5": {"name": "두부", "kind": "food", "shelf_hours": 24}, "Gab7c8b3d": {"name": "계란", "kind": "food", "shelf_hours": 300}}
_ts = [{"sku": k} for k in ("t1", "t2", "t3", "t4", "t5", "Gab7c8b3d") for _ in range(3)] + [{"sku": "t6"}, {"sku": "t7"}, {"sku": "t7"}]
_to = {k: {"sold": 1} for k in ("t1", "t2", "t3", "t4", "t5", "t6", "Gab7c8b3d")}
_sh = {k: {"B": {"median": 5000}, "A": {"median": 6000}} for k in _tc}
_tl = tail_lines(_ts, _to, _tc, {}, _sh, [], 0)
assert [t["sku"] for t in _tl] == ["t1", "t3"] and _tl[0]["caps"]["B"] == int((5000 * REF * 0.99 - 313) / 1.10) and _tl[0]["min_b_hours"] == 4 and _tl[0]["qty"] == 1
assert tail_lines(_ts, _to, _tc, {}, _sh, [], 90001) == [] and tail_lines(_ts, _to, _tc, {"t1": 1}, _sh, ["t3"], 0) == []
assert [t["sku"] for t in tail_lines(_ts, {}, _tc, {}, _sh, [], 0)] == ["t1", "t3"]   # never sold here: still in (23:2x)
assert all(t["sku"] != "t7" for t in tail_lines(_ts, _to, {**_tc, "t7": {"name": "김", "kind": "food", "shelf_hours": 200}}, {}, {**_sh, "t7": {"B": {"median": 5000}}}, [], 0)) and tail_lines(_ts, _to, _tc, {}, {"t1": {"B": {"median": 5000}}}, [], 0)[0]["caps"] == {"B": int((5000 * REF * 0.99 - 313) / 1.10)}


def own_a_cap(items, own_priced, sold_rows, now, min_n=3):
    """12-10 (diagnosis): an own_top SKU's A cap from our own six-hour A median, as b_cap_market does B (net / 1.10); under three
    A sales of ours, no A is bought in this window. SKUs with a market price keep the old rule."""
    out = []
    for i in items:
        c = dict(i.get("caps") or {})
        if i["sku"] in own_priced and c.get("A"):
            a = [int(x[3]) for x in sold_rows if x[1] == i["sku"] and x[2] == "A" and x[0] > now - 6 * 3600]
            # 12-14 18:5x (owner '시험 끝내기', diagnosis): rice 2kg stands in for the empty 5kg; one A sale of ours is enough on the last day
            lim = int((statistics.median(a) * REF * 0.99 - 210 - GAS_SHARE) / 1.10) if len(a) >= (1 if i["sku"] == "G3c4127d8" else min_n) else 0
            if lim < int(c["A"]):
                c["A"] = max(lim, 0); i = dict(i, caps=c, max_unit_cost=max(c.values()), own_a_cap=True)
        out.append(i)
    return out


def own_top(sku, sold_rows, catalog, now, min_n=3):
    """12-10 05:25: rice 2kg (CORE6) lost its buy line at 04:40, 'no market sale in six hours to price it by': no other shop sold it
    in public for six hours while we sold 11. Then our own six-hour sales price it (a core SKU only, three sales or more)."""
    a = [int(x[3]) for x in sold_rows if x[1] == sku and x[0] > now - 6 * 3600]
    if len(a) < min_n: return None
    c = (catalog or {}).get(sku) or {}
    return {"sku": sku, "name": c.get("name", sku), "sold": len(a), "median_price": int(statistics.median(a)), "min_price": min(a),
            "list_price": c.get("list_price"), "kind": c.get("kind"), "shelf_hours": c.get("shelf_hours"), "own": True}


_n = 1796847900
assert own_top("G3c4127d8", [[_n - 60, "G3c4127d8", "B", 5076], [_n - 99, "G3c4127d8", "A", 5945], [_n - 9, "G3c4127d8", "B", 5100], [_n - 7 * 3600, "G3c4127d8", "B", 1]], {"G3c4127d8": {"name": "쌀", "list_price": 9900}}, _n)["median_price"] == 5100
assert own_top("G3c4127d8", [[_n - 60, "G3c4127d8", "B", 5076]], {}, _n) is None
_oa = own_a_cap([{"sku": "r", "caps": {"B": 4411, "A": 5930}}, {"sku": "q", "caps": {"A": 5930}}, {"sku": "m", "caps": {"A": 5930}}], {"r", "q"},
                [[_n - 9, "r", "A", 5945]] * 3 + [[_n - 9, "q", "A", 5945]], _n)
assert _oa[0]["caps"]["A"] == int((5945 * REF * 0.99 - 210 - GAS_SHARE) / 1.10) and math.ceil((_oa[0]["caps"]["A"] * 1.10 + 210 + GAS_SHARE) / 0.99) <= 5945 * REF + 1
assert _oa[1]["caps"]["A"] == 0 and _oa[2]["caps"]["A"] == 5930      # q: one A sale of ours, no A; m: market-priced, unchanged


def buy_plan(root, top, ours, now, stock=None, catalog=None, trend=1.0, basket=None):
    """The rule-based buy plan the shop's supply tool executes (HQ rule, no model). An item qualifies when it is food,
    lists at or under policy.stock.never... and prefer limits, sold at least MIN_SOLD times in the window at other
    shops, and its market median leaves our floor margin even at a pessimistic cost. We hold at most one lot of an
    SKU: an SKU we bought and have not sold out is not bought again; an SKU that sold out here is rebought first.
    max_unit_cost is the dearest unit cost at which the market median still covers cost + fee (1% + 210) + 5%:
    the tool must refuse a quote above it. The tool also checks the real inventory, the window and the limits."""
    policy = json.loads((root / "policy.json").read_text(encoding="utf-8"))
    try:                                                  # 12-09 owner '승인' (매출 확대안): one flag, its own stop conditions (hq/push_guard.py)
        import push_guard
        push = push_guard.active(root, now)
    except Exception as e:
        push = False; print(f"[marketing] push guard failed, push off: {type(e).__name__}: {e}")
    global REF
    REF = float((policy.get("price") or {}).get("ref_share", 0.97))   # owner 11-29 20:05 (PRICE-1Z9): 1.00, the market median itself
    st = policy.get("stock", {})
    qty = int(st.get("buy_units_per_sku", 2))
    cap_window = int(st.get("max_per_window", 100000))
    # Owner, 11-26 06:00: buy no more in six hours than the shop sold in six hours (the 400,000-a-day cap was never
    # enforced and 1,004,394 went out in 24 hours). A small floor keeps an empty shop from never buying again.
    # Owner, 11-26 19:30: how much to buy comes from where the cash is heading, not from a fixed floor. From the ledger:
    # each SKU's own sales an hour (6 h and 12 h, bent by the market's trend) and what an A/B unit of it brought in. What
    # that demand would bring in over six hours is the money there is to spend (70% of it while the round's cash is
    # under zero, owner 08:25); what was already paid in six hours comes off. An SKU gets only the units it should sell in
    # the next hours, less what is on the shelf. (A sold unit made +2,188 at grade A, +1,314 at B, -134 at C; a quarter
    # of what supply draws is C; and the 20,000-a-window floor alone could spend 360,000 in six hours.)
    rev6 = bought6 = cash_round = potential = servable = 0
    spend_ratio, rate, avg_net, c_units, c_long, expired6 = 1.0, {}, {}, {}, {}, {}
    tiers = st.get("tiers") or {}
    try:                                                  # 19:3x: the raised A floors yield while the shelf's cost is over 150,000
        fs_p = root / "hq" / "floor_state.json"
        was = json.loads(fs_p.read_text(encoding="utf-8")).get("low", False) if fs_p.exists() else False
        inv_last = (json.loads((root / "hq" / "metrics.jsonl").read_text(encoding="utf-8").splitlines()[-1]).get("h6") or {}).get("inv_cost")
        low = low_floors(inv_last, was)
        if low != was or not fs_p.exists(): fs_p.write_text(json.dumps({"low": low, "inv": inv_last, "ts": int(now)}), encoding="utf-8")
        if low and (tiers.get("A") or {}).get("floor_low"):
            tiers = dict(tiers, A=dict(tiers["A"], floor=dict(tiers["A"].get("floor") or {}, **tiers["A"]["floor_low"])))
    except (OSError, ValueError, IndexError):
        pass
    # 12-01 13:3x: caps from the market's 24-hour settles (hq/market_state.json sales), held hour to hour in hq/caps_state.json;
    # the window's money counted at what we really paid (24-hour median of our own unit prices), the market's B median x 0.9 else
    med24, n24, paid24 = {}, {}, {}
    try:
        xs = [x for x in json.loads((root / "hq" / "market_state.json").read_text(encoding="utf-8")).get("sales24", []) if x.get("ts", 0) > now - 86400]
        for k2 in {(x.get("sku"), x.get("grade")) for x in xs}:
            v = sorted(float(x["amount"]) for x in xs if (x.get("sku"), x.get("grade")) == k2 and x.get("amount"))
            if v: med24[k2], n24[k2] = statistics.median(v), len(v)
    except (OSError, ValueError, KeyError):
        pass
    try:
        for line in (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-4000:]:
            if '"bought"' not in line: continue
            r = json.loads(line)
            if r.get("type") == "supply" and r.get("status") == "bought" and r.get("ts", 0) > now - 86400 and r.get("qty"):
                paid24.setdefault(r["sku"], []).append(float(r.get("credits") or 0) / int(r["qty"]))
    except (OSError, ValueError):
        pass
    exp_cost = lambda k, lp: int(statistics.median(paid24[k])) if paid24.get(k) else int(med24.get((k, "B"), lp * 0.6 / 0.9) * 0.9)
    caps_p = root / "hq" / "caps_state.json"
    try: cstate = json.loads(caps_p.read_text(encoding="utf-8"))
    except (OSError, ValueError): cstate = {}
    try:
        cs = json.loads((root / "hq" / "cash_state.json").read_text(encoding="utf-8"))
        for ts, k2 in cs.get("expired", []):
            if ts > now - 6 * 3600: expired6[k2] = expired6.get(k2, 0) + 1
        sales6 = 0
        for ts, kind, amt in cs["events"]:
            cash_round += amt if kind == "sale" else -amt if kind == "supply" else 0
            if ts > now - 6 * 3600:
                if kind == "sale": rev6 += amt; sales6 += 1
                elif kind == "supply": bought6 += amt
        # 11-26 19:40: A/B demand is met by A/B units only. Counting a C unit as half a unit of stock left eggs, kimchi
        # and soy milk "covered" by five C units each while A/B sales fell from 21 to 7 in six hours; C sold 7 either way.
        names = {(catalog or {}).get(k, {}).get("name"): k for k in (stock or {})}
        for x in json.loads((root / "app" / "live.json").read_text(encoding="utf-8")).get("stock", []):
            if x.get("grade") == "C" and names.get(x.get("name")):
                c_units[names[x["name"]]] = c_units.get(names[x["name"]], 0) + x.get("count", 0)
                # shortcut: the line's hours are its cheapest unit's, so a line with one clearance unit counts as 0 long-dated
                if not x.get("clear") and (x.get("hours") or 0) >= 24: c_long[names[x["name"]]] = x.get("count", 0)
        s6, s12, nsum, ncnt, c6, cnet, s24 = {}, {}, {}, {}, {}, {}, {}
        for ts, sku, grade, net in cs.get("sold", []):
            if grade == "C":
                if ts > now - 6 * 3600: c6[sku] = c6.get(sku, 0) + 1; cnet[sku] = cnet.get(sku, 0) + net
                continue
            if ts > now - 24 * 3600: s24[sku] = s24.get(sku, 0) + 1
            if ts > now - 12 * 3600: s12[sku] = s12.get(sku, 0) + 1
            if ts > now - 6 * 3600: s6[sku] = s6.get(sku, 0) + 1
            nsum[sku] = nsum.get(sku, 0) + net; ncnt[sku] = ncnt.get(sku, 0) + 1
        avg_net = {k: nsum[k] / ncnt[k] for k in nsum}
        rate = {k: (s6.get(k, 0) / 6 + s12.get(k, 0) / 12) / 2 * trend for k in s24}    # A/B units an hour
        for k in s24:                                    # no A/B unit on the shelf: recent sales say nothing about demand,
            if (stock or {}).get(k, 0) - c_units.get(k, 0) <= 0:                         # so the day's rate stands in
                rate[k] = max(rate[k], s24[k] / 24 * trend)
        potential = sum(r * 6 * avg_net.get(k, 0) for k, r in rate.items())
        tight = cash_round < 0 and sales6 >= int(st.get("spend_ratio_stop_sales_6h", 35))
        spend_ratio = float(st.get("spend_ratio", 1.0)) if tight else 1.0
        # what the shelf as it stands can bring in over six hours: A/B at their rate, C at the rate C really sold
        servable = sum(min(r * 6, max(0, (stock or {}).get(k, 0) - c_units.get(k, 0))) * avg_net.get(k, 0) for k, r in rate.items()) \
            + sum(min(c6.get(k, 0) * trend, n) * (cnet[k] / c6[k]) for k, n in c_units.items() if c6.get(k))
        empty = sum((stock or {}).values()) - sum(c_units.values()) < int(st.get("empty_shelf_units", 10))   # almost no A/B left: the floor applies
        if st.get("max_spend_6h") == "revenue_6h":
            room = spend_ratio * potential - bought6
            # The whole room in one window. A third a window (11-26 23:45) left eggs, kimchi, mackerel and spinach, all with
            # no A/B unit on the shelf, "over budget" behind 15,647 of cheaper lines (11-27 04:13). The room is already no more
            # than six hours of demand, and each line no more than what it should sell in 4-6 hours.
            cap_window = int(min(cap_window, max(int(st.get("spend_floor_per_window", 20000)) if empty else 0, room)))
    except (OSError, ValueError, KeyError):
        pass
    max_skus = int((st.get("sku_count") or [10, 30])[1])
    try: lev = {k: v["value"] for k, v in json.loads((root / "hq" / "levers.json").read_text(encoding="utf-8")).items()}
    except (OSError, ValueError, KeyError, TypeError): lev = {}       # hq/levers.json: numbers apply.py may move inside the owner's range
    depth = int(lev.get("core_depth", st.get("core_depth", qty)))             # units to keep of what sells here (HQ 11-25: 4)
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
        have = {s: int(stock.get(s, 0)) - c_units.get(s, 0) for s in set(have) | set(stock)}   # A and B units: five C units of
        # eggs are not "eggs in stock" for the customer who asks for A or B (11-26: they kept every best seller out of the plan)
    fam = {}
    for s_, n_ in (stock or {}).items():
        f = family((catalog or {}).get(s_, {}).get("name"))
        if f: fam[f] = fam.get(f, 0) + max(0, int(n_) - c_units.get(s_, 0))      # A and B units of the family
    held = {s for s, o in ours.items() if (have.get(s, 0) > 0 if stock is not None else o["bought"] > o["sold"])
            and now - o.get("last_buy", 0) < 4 * 86400}
    selling = {s: o["sold"] for s, o in ours.items() if o["sold"] and 0 < have[s] < depth_of(s)}   # sells here: keep it deep
    held -= set(selling)                                 # top these up: buy back what was sold
    sold_out = {s for s, o in ours.items() if o["bought"] and o["sold"] and (have.get(s, 0) == 0 if stock is not None else o["sold"] >= o["bought"])}
    wanted = {}                                           # the needs ledger: words at least 2 customers asked us for
    try:
        for w, n, people in json.loads((root / "data" / "needs.json").read_text(encoding="utf-8")).get("asked_us", []):
            if people >= int(lev.get("needs_people", 2)) and len(w) >= 2: wanted[w] = n
        for fam_, nf, _short, people, *_ in json.loads((root / "data" / "needs.json").read_text(encoding="utf-8")).get("forum", []):
            if people >= 10: wanted.setdefault(fam_, nf)  # the whole market's customers could not find it (tofu: 83 posts, 53 people)
    except (OSError, ValueError):
        pass
    trial_max, trials = int(lev.get("needs_trials_per_window", st.get("needs_trials_per_window", 2))), 0
    trial_spend = 0
    if push: trial_max = max(trial_max, 5)                # 12-09 push: the top 5 asked-for foods, qty 1 each, 40,000 in all (B/A only: supply refuses C)
    items, total = [], 0
    # First mover (policy.stock.first_mover, owner 11-27): what the whole market's customers ask for and nobody stocks, so no
    # market price or sales exist to qualify it. Two units, ahead of everything else. Tofu: 83 forum posts by 53 customers
    # could not find "one block of tofu"; the catalog has a single 300 g pack at 5,000.
    rr = (policy.get("price") or {}).get("grade_ratio_of_list") or {}
    med_of = {t["sku"]: t.get("median_price") for t in top}
    focus = st.get("focus_skus") or []
    for sku in ([] if focus else st.get("first_mover") or []):
        c, o = (catalog or {}).get(sku) or {}, ours.get(sku) or {}
        if sku in (st.get("no_buy") or []) or (o.get("bought", 0) >= 2 and not o.get("sold") and now - o.get("last_buy", 0) > 6 * 3600):
            continue                                     # a trial that sold nothing in six hours is over
        n, lp = 2 - have.get(sku, 0), c.get("list_price") or 0
        cost = int(lp * 0.55)
        if n > 0 and lp and cost * n <= cap_window:   # first in the plan: it takes its two units before the ranked lines
            items.append({"sku": sku, "name": c.get("name"), "qty": n, "max_unit_cost": int(((med_of.get(sku) * REF if med_of.get(sku) else lp * float(rr.get("B", 0.73))) * 0.99 - 210 - GAS_SHARE) / 1.10),
                             "top_up": (stock or {}).get(sku, 0) > 0, "expected_unit_cost": cost, "market_median": None, "sold_6h": 0,
                             "expected_margin": None, "why": "first mover: customers across the market could not find it"})
            total += cost * n
    def roi(sku):
        """A/B units an hour x profit a unit / what a unit costs: rice at 9,716 a unit took the whole window on 11-27 04:00
        and eggs, kimchi and spinach were 'over budget'."""
        o = ours.get(sku) or {}
        paid = o["cost_sum"] / o["cost_qty"] if o.get("cost_qty") else 0
        return rate.get(sku, 0) * (avg_net.get(sku, 0) - paid) / paid if paid else 0
    # The core shelf: the market's six best sellers among what we have sold five times or more (11-27: eggs 70, 취나물 61,
    # tea 53, spinach 38, kimchi 31 market sales in six hours; ours sold 15-27 each and stood at 0-2 A/B units). Our own
    # rate for them is low only because they were out, so they come first and are kept at two A/B units at least.
    core = {t["sku"] for t in sorted((t for t in top if (ours.get(t["sku"]) or {}).get("sold", 0) >= 5), key=lambda t: -t["sold"])[:6]}
    if basket:                                           # better: what our own customers buy most, wherever they buy it
        core = {t["sku"] for t in sorted((t for t in top if basket.get(t["sku"]) and t.get("kind") == "food"), key=lambda t: -basket[t["sku"]])[:8]}
    ranked = sorted(top, key=lambda t: (t["sku"] not in core, t["sku"] not in sold_out and t["sku"] not in selling,          # core, then proven here,
                                        -roi(t["sku"]), -t["sold"]))   # by profit an hour for each credit tied up   # what sold out here first, then the market's best sellers
    skipped = {}                                         # why a SKU proven here is not in the plan (read by HQ and the diagnosis)
    why = lambda t, r: (t["sku"] in sold_out or t["sku"] in selling) and skipped.setdefault(t["sku"], f'{str(t["name"])[:18]}: {r} [A/B an hour {rate.get(t["sku"], 0):.2f}, roi {roi(t["sku"]):.3f}, A/B on shelf {have.get(t["sku"], 0)}, window {cap_window}]')
    # Focus (owner 11-27 09:45). By the ledger four SKUs made money (kimchi +10,812, rice +10,177, eggs +9,136, 취나물
    # +4,210; 76-96% of what was bought sold) and the other 24 lost 227,918. And the six-hour budget above is our own A/B
    # sales rate: an empty shelf lowers it, which empties the shelf. So with policy.stock.focus_skus set, only those are
    # bought, up to focus_share of the market's six-hour sales in A/B units on the shelf, and nothing else until the list
    # is lifted. Spending follows sales by itself: a line is only target minus the A/B units standing there. The unit cap
    # is where a unit stops paying when one in four is drawn at C (C nets about 0.8 of an A/B unit here), not cost + 10%.
    by_sku = {t["sku"]: t for t in top}
    try: price_sheet = json.loads((root / "data" / "prices.json").read_text(encoding="utf-8")).get("skus") or {}   # other shops' medians by grade
    except (OSError, ValueError): price_sheet = {}
    # The last word on a line is a judgment, not a count (owner 11-27 10:55). Every rule above looks at one number (A/B
    # units on the shelf) and rice passed it four times in an hour. The judgment asks what the last six hours say about
    # this SKU as a whole: what we bought of it against what customers took, any grade. Bought more than sold by the
    # target or more: the shelf is not short, it is not selling, and another unit is not the answer.
    b6, s6all, judgment = {}, {}, {}
    try:
        for line in (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-3000:]:
            try: r = json.loads(line)
            except ValueError: continue
            if r.get("type") == "supply" and r.get("status") == "bought" and r.get("ts", 0) > now - 6 * 3600:
                # 11-28: A and B units only, on both sides. The C units bought before the quote's grade was read (eggs: 3 of 6)
                # counted as "bought, not sold" and held the best seller at one A/B unit on the shelf.
                gr = r.get("grades")
                b6[r.get("sku")] = b6.get(r.get("sku"), 0) + (sum(1 for g in gr if g in ("A", "B")) if gr else int(r.get("qty") or 0))
        for ts, sk, _g, _n in json.loads((root / "hq" / "cash_state.json").read_text(encoding="utf-8")).get("sold", []):
            if ts > now - 6 * 3600 and _g != "C": s6all[sk] = s6all.get(sk, 0) + 1
    except (OSError, ValueError):
        pass
    # demand_drop (11-28, diagnosis 22-2): kimchi was 'may buy' while the forum asked for it 4 times in three hours against 13.
    # A focus SKU whose family's forum asks AND whose market sales both fell under 40% of the three hours before is not
    # bought this window. Like the judgment it holds only while an A/B unit is on the shelf (the owner: no new bottleneck).
    drop = {}
    try:
        rad = json.loads((root / "hq" / "demand_radar.json").read_text(encoding="utf-8"))
        for r in rad["families"] if rad.get("updated", 0) > now - 3600 else []:
            for sk, (l3, p3) in (r.get("skus") or {}).items():
                if r["prev_3h"] >= 5 and r["last_3h"] < 0.4 * r["prev_3h"] and p3 and l3 < 0.4 * p3:
                    drop[sk] = f'forum {r["last_3h"]} against {r["prev_3h"]}, market sales {l3} against {p3} (three hours, the three before)'
    except (OSError, ValueError, KeyError):
        pass
    # owner 11-29 15:55 (shelf expansion) and 16:00 ('8만으로 걸어'): the expansion SKUs may spend at most budget credits in its
    # hours from since; past that each goes back to its earlier target (base, 0 = not bought) and the windows refill only that.
    ex, ex_spent = st.get("expansion") or {}, 0
    if ex and now < float(ex.get("since", 0)) + float(ex.get("hours", 6)) * 3600:
        ex_spent = expansion_spent(root, ex)
    ex_over = bool(ex) and ex_spent >= float(ex.get("budget", 0)) and now < float(ex.get("since", 0)) + float(ex.get("hours", 6)) * 3600
    bo_off = boost_off(root, st.get("boost") or {}, now)   # owner 11-29 20:00 (SHELF-8V3): the +25% targets stop on their own
    # 12-01 09:18 (diagnosis, STOCK-20 '1. 시험하고'): shelf units went 28 -> 21. Water and coffee got no line ('over this window's
    # limit': the window's 75,000 went to the lines before them) and 둥굴레·rice got one unit a window from the 8-quote limit. While
    # the test runs and its money guards hold, its SKUs take one line of up to line_max units, paid from the test's own 70,000
    # (spent + planned at the dearest cap), not from the window's money. qty 3, not the whole gap: a quote with one C unit is
    # refused whole, and with these SKUs' C share (~30%) expected units a quote are 0.7 (1), 1.0 (2), 1.05 (3), 0.98 (4).
    ex_live = set()
    if ex and not ex_over and now < float(ex.get("since", 0)) + float(ex.get("hours", 6)) * 3600 \
            and not boost_off(root, {"stop_spend_ratio": ex.get("stop_spend_ratio", 1.0), "revert_cash": ex.get("revert_cash", -50000)}, now):
        ex_live = set(ex.get("base") or {})
    ex_room, ex_planned, ex_line = float(ex.get("budget", 0)) - ex_spent, 0, int(ex.get("line_max", 3))
    if focus: cap_window = int(st.get("max_per_window", 100000))
    base_cap = cap_window
    try:                                                  # 21:5x: over 100k of stock, put back only what sold in the hour
        inv_rc = (json.loads((root / "hq" / "metrics.jsonl").read_text(encoding="utf-8").splitlines()[-1]).get("h6") or {}).get("inv_cost")
        sold3h = [x for x in json.loads((root / "hq" / "cash_state.json").read_text(encoding="utf-8")).get("sold", []) if x[0] > now - 3 * 3600]
        sold_cost = sum(exp_cost(x[1], ((catalog or {}).get(x[1]) or {}).get("list_price") or 0) for x in sold3h) / 3   # an hour, over three
        # 12-03 (owner '재고 조금 더 적극적으로'): with per-item targets the stock line (180k) governs and a window may spend its 75,000
        cap_window = (cap_window if load_flags(root / "hq" / "flags.json")["inventory_target"] else replenish_cap(inv_rc, sold_cost, base=cap_window))
        replenish = {"inv": inv_rc, "sold_3h": len(sold3h), "sold_cost_hour_3h": int(sold_cost), "cap": cap_window}
    except (OSError, ValueError, IndexError, KeyError):
        replenish = None
    # 11-30 09:54: 새청무 5kg (the market's best seller) got no line, 'over this window's limit': the window's money went down the
    # policy's list order and ran out before it, and three earlier lines were cut by the quote limit anyway. The money goes to the
    # focus SKUs the market buys most first.
    # the window's money: A first, then B, untiered, C; inside a tier what we sold in six hours (13:35: yogurt, market 9 / ours 2,
    # took the money before kimchi, ours 7), then the market's count
    try: own_sold = json.loads((root / "hq" / "cash_state.json").read_text(encoding="utf-8")).get("sold", [])
    except (OSError, ValueError): own_sold = []
    own_priced = set()                                     # SKUs priced by own_top in this plan (own_caps)
    for sku in sorted(focus, key=lambda k: ({"A": 0, "B": 1, None: 2, "C": 3}[tier_of(tiers, k, expired6)], -s6all.get(k, 0), -int((by_sku.get(k) or {}).get("sold") or 0))):
        t, mine = by_sku.get(sku), ours.get(sku) or {}
        if (not t or not t.get("median_price")) and sku in CORE7:
            t = own_top(sku, own_sold, catalog, now) or t
            if t and t.get("own"): own_priced.add(sku)
        if not t or not t.get("median_price"):
            skipped[sku] = "focus: no market sale in six hours to price it by"; continue
        # owner 11-29: an SKU is not bought while more than N units of it (any grade) stand on the shelf (policy.stock.pause_above_stock).
        # Washed rice: 6 C units, and the market bought it twice in six hours; one more A unit is one more unit that waits.
        if stock is not None and int(stock.get(sku, 0)) > int((st.get("pause_above_stock") or {}).get(sku, 10 ** 6)):
            skipped[sku] = f'paused: {int(stock.get(sku, 0))} units on the shelf, more than {st["pause_above_stock"][sku]}'; continue
        target = min(int((st.get("focus_max_units_by_sku") or {}).get(sku, st.get("focus_max_units", 99))), max(int((st.get("focus_min_units_by_sku") or {}).get(sku, 2)), math.ceil(float(st.get("focus_share", 0.10)) * t["sold"])))   # a floor per SKU (11-29: kimchi 3)   # owner 11-27: at most 2; a unit that waits ages from B to C
        if 0 < shelf.get(sku, 0) <= int(st.get("short_shelf_hours", 24)): target = min(target, 2)   # keeps a day: never deep
        # 20:26: 새청무 (market 90 in 6 h, A tier) was 'boost off: spend_ratio 1.06' -> boost base 0 -> no line. An A SKU keeps its
        # floor (the tiers' order and cash_cut still apply; money_stop still stops everything); the boost only takes back its extra.
        if bo_off and sku in (st["boost"].get("base") or {}) and tier_of(tiers, sku, expired6) != "A":
            target = min(target, int(st["boost"]["base"][sku]))
            if target <= 0:
                skipped[sku] = f"boost off: {bo_off}"; continue
        if ex_over and sku in (ex.get("base") or {}):
            target = min(target, int(ex["base"][sku]))
            if target <= 0:
                skipped[sku] = f'expansion budget spent: {int(ex_spent)} of {ex["budget"]} since it began'; continue
        tier, floor = tier_of(tiers, sku, expired6), tier_floor(tiers, sku)
        if tier:
            target = tier_target(tiers, tier, sku, s6all.get(sku, 0), target)
            if target <= 0:
                skipped[sku] = f'C단: 6시간 판매 {s6all.get(sku, 0)}개, {tiers["C"].get("min_sold_6h", 2)}개 미만이라 사지 않음'; continue
        a_short = tier == "A" and have.get(sku, 0) < floor    # an A SKU under its floor is bought whatever the six hours say
        over = b6.get(sku, 0) - s6all.get(sku, 0)
        # The judgment must not become the next bottleneck (owner 11-27 11:00): it holds only while there is something to
        # sell. With no A/B unit left the SKU gets one unit a window, whatever the six hours say: an empty shelf sells nothing
        # and that is how the six-hour budget starved eggs and kimchi on 11-26.
        empty = have.get(sku, 0) <= 0
        judgment[sku] = {"bought_6h": b6.get(sku, 0), "sold_6h": s6all.get(sku, 0), "target": target, "ab_on_shelf": have.get(sku, 0),
                         "verdict": "one unit: no A/B left" if over >= target and empty else "hold" if over >= target else "may buy"}
        if sku in drop and not empty and not a_short:
            judgment[sku]["verdict"] = "hold: demand_drop"
            skipped[sku] = f"demand_drop: {drop[sku]}"; continue
        if over >= target and empty and not a_short: target = 1
        elif over >= target and not a_short:
            skipped[sku] = f'judgment: bought {b6.get(sku, 0)} and sold {s6all.get(sku, 0)} in six hours; it is not short, it is not selling'; continue
        # 11-28 14:50 (owner): the rule 'an SKU with 2 unsold long-dated C units is not bought' (11-27) is lifted. It was there
        # because part of every draw landed at C; since supply reads the quote's grade no C unit is bought (0 of 14), and it
        # kept rice at no A/B unit for a day beside 6 C units nobody took while the market sold rice B five times in six hours.
        # 13:25: rice 2kg (A and STOCK-20) had no A/B unit and no line: STOCK-20's 70,000 was spent (58,343 + 10,044 planned)
        # and its lines only drew on that money. When the test cannot pay for a unit, an A SKU under its floor goes on the window's.
        use_ex = sku in ex_live and ex_room - ex_planned >= float(t.get("list_price") or 0) * 0.7
        if sku in ex_live and not use_ex: target = min(target, floor)   # the window pays for the A floor only, not for STOCK-20's depth
        one_line = use_ex or tier == "A"           # one line of up to line_max units (C share ~30%: 3 is the best quote)
        # 12-01 12:25: eggs and 취나물 took 4 one-unit lines' money each (25,800 + 7,900) and the 8-quote round robin sent 2 of
        # each; kimchi (8 sold in 6 h) was 'over this window's limit' two hours running behind money no quote used. One-unit
        # lines: at most max_lines_per_sku (2) a window.
        n = min(ex_line if use_ex else int((tiers.get("A") or {}).get("line_max", 3)) if tier == "A" else int(st.get("max_lines_per_sku", 2)), target - max(0, have.get(sku, 0)))
        expect = exp_cost(sku, t.get("list_price") or 0)   # what we really pay (13:3x), not the cap
        if n <= 0:
            skipped[sku] = f'focus: {have.get(sku, 0)} A/B on the shelf covers the target {target}'; continue
        if not use_ex and total + expect * n > cap_window:
            skipped[sku] = f"focus: over this window's limit ({int(total)} + {expect} x {n} > {cap_window})"; continue
        # The quote's price tells the grade before we pay (11-28, 48 units bought with their grade logged): against the list
        # price C cost 0.26-0.44, B 0.43-0.53, and the quotes our cap refused stood at 0.52-0.60. A cap alone kept the cheap
        # draws: 46% of what we bought was C (the market draws 25%), and the dear ones we refused were the A units, the
        # best earners (eggs: A +2,586 a unit, B +1,509, C -730). So a line names the unit prices it takes: the B band up to
        # where a B unit still pays, and the A band up to where an A unit pays. One unit a quote, or two grades hide in one sum.
        lpz = t.get("list_price") or 0
        gm = (price_sheet.get(sku) or {})
        bnet = ((gm.get("B") or {}).get("median") or t["median_price"]) * REF * 0.99 - 210
        anet = ((gm.get("A") or {}).get("median") or lpz * 0.85) * REF * 0.99 - 210
        bands = [[int(lpz * C_UNDER), int(min(lpz * A_FROM, 0.95 * bnet - GAS_SHARE))], [int(lpz * A_FROM), int(min(lpz * 0.70, 0.95 * anet - GAS_SHARE))]]
        bands = [x for x in bands if lpz and x[1] > x[0]]
        if not bands:
            skipped[sku] = "focus: no unit price at which a B or an A unit of it pays at the market's price now"; continue
        # 11-28 09:50: the quote itself lists each unit's grade (diagnosis, market server quote_view); the tool reads it and
        # the bands stay as the fallback if a quote comes without grades. caps: the dearest unit price that still pays at
        # that grade's market price. No spare try: the market answers the same sku and qty with the same quote for 120 s,
        # and going around that would be a trick; a C quote means this window is skipped for the SKU.
        cm = st.get("cap_share_of_net") or {}            # owner 11-28: A 0.98. The 5% off was for the C draws nobody buys now; an A unit
        # has the longest life left, a B unit can still age to C on the shelf, so B keeps 0.95
        caps = {"B": int(float(cm.get("B", 0.95)) * bnet - GAS_SHARE), "A": int(float(cm.get("A", 0.95)) * anet - GAS_SHARE)}
        # owner 11-29 10:25: a focus SKU with no A/B unit on the shelf may be bought at break-even (the B cap goes to 1.00 of what a
        # B unit nets at the market's price). 17 of 21 quotes were refused in 70 minutes, mostly 3-9% over the cap, and kimchi and
        # 취나물 stood at zero: an empty shelf sells nothing and sends the customer to another shop. With a unit on the shelf the cap is the usual one.
        out_of_stock = have.get(sku, 0) <= 0
        if out_of_stock and st.get("stockout_cap_share_b"):
            caps = dict(caps, B=int(float(st["stockout_cap_share_b"]) * bnet - GAS_SHARE))
        if tier:
            for g in ("A", "B"):
                cs0 = cstate.setdefault(sku, {}).setdefault(g, {"cap": caps[g], "ts": 0, "base": caps[g], "base_ts": now})
                if now - cs0.get("base_ts", now) >= 86400: cs0["base"], cs0["base_ts"] = cs0["cap"], now
                if now - cs0["ts"] >= 3600:
                    cs0["cap"], cs0["ts"] = cap_formula(med24.get((sku, g)), tier, n24.get((sku, g), 0), cs0["cap"], cs0["base"]), now
                caps[g] = int(cs0["cap"])
            # 12-03 08:2x: the 24-hour formula replaced the owner's stockout break-even cap (11-29) for tiered SKUs; kimchi B at
            # 8,359 (break-even 8,569) was refused against 7,908 with none on the shelf. Out of stock, the larger of the two.
            if out_of_stock and st.get("stockout_cap_share_b"):
                caps["B"] = max(caps["B"], int(float(st["stockout_cap_share_b"]) * bnet - GAS_SHARE))
        tr = (st.get("cap_trial") or {}).get(sku)
        if tr:
            got = 0
            for line in (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-4000:]:
                if '"bought"' in line and sku in line:
                    r = json.loads(line)
                    if r.get("type") == "supply" and r.get("status") == "bought" and r.get("sku") == sku and r.get("ts", 0) >= tr["since"]: got += int(r.get("qty") or 0)
            caps, n = cap_trial_caps(caps, tr, got, expansion_spent(root, {"base": {sku: 0}, "since": tr["since"]}), n)
        tb = (st.get("trial_budget") or {}).get(sku)      # owner 12-01 10:3x ('네, 시험해', 삼겹살): a total for the trial, then stop
        if tb:
            spent_tb = expansion_spent(root, {"base": {sku: 0}, "since": tb["since"]})
            per = (float(tb["budget"]) - spent_tb) / max(1, n)   # each unit's share of what is left: 17,000 / 2 = 8,500, under the 11,110 break-even cap
            caps = {g: min(c, int(per)) for g, c in caps.items()}
            if per < bands[0][0]:
                skipped[sku] = f'시험 총액: {int(spent_tb)} 씀, {tb["budget"]} 안에서 한 개 더 살 수 없음(멈춤, 보고)'; continue
        if use_ex:
            hi = max(caps.values())
            n = min(n, int((ex_room - ex_planned) // hi)) if hi > 0 else 0
            if n <= 0:
                skipped[sku] = f'STOCK-20 budget: {int(ex_spent)} spent + {int(ex_planned)} planned of {ex["budget"]}'; continue
            ex_planned += hi * n
        if not use_ex: total += expect * n                 # counted only for a line that is made (13:40: the 삼겹살 trial's skipped line held 8,300)
        for i in range(1 if one_line else n):
            items.append({"sku": sku, "name": t["name"], "qty": n if one_line else 1, "want": n, "tier": tier,
                          "rank": line_rank(tier, have.get(sku, 0), floor, use_ex), "stock20": use_ex, "bands": bands, "caps": caps, "max_unit_cost": max(caps.values()),
                          # 11-29: with none on the shelf a B unit with 2 hours of B life is taken (eggs sold 7 in 3 hours: one goes in about
                          # 25 minutes); with some on the shelf it must have 4. Eggs stood at zero after two B quotes with 3 hours were passed over.
                          "min_b_hours": 2 if out_of_stock else 4,
                          # 11-29 11:02: the branch manager held eggs 'A/B 0 and not selling' three times; they were at 0 because 13 sold
                          # in seven hours. A focus SKU that is empty and sold 2+ in six hours is not the manager's to hold.
                          # 11-29 15:04: 둥굴레차 (owner 14:50 '둘 다 진행') was held as 'no sale in six hours': a new SKU has none yet.
                          # An SKU the owner added (policy.stock.owner_no_hold) is not the manager's to hold, like a trial line.
                          "no_hold": bool(out_of_stock and s6all.get(sku, 0) >= 2) or sku in (st.get("owner_no_hold") or []),
                          "top_up": True, "expected_unit_cost": expect, "market_median": t["median_price"],
                          "sold_6h": t["sold"], "expected_margin": int(bnet - expect - GAS_SHARE),
                          "why": f'focus: {n} of {target} A/B units wanted; takes a unit at {bands} (B band, A band), passes over a C-priced quote'})
    # A trial outside the focus list (policy.stock.trial_skus, owner 11-28): one unit, at a B or A price only, under its own
    # cap. Sold: one more at the next window. Unsold 48 hours after it was bought (or gone without a sale): the trial is over.
    for sku, cfg in (st.get("trial_skus") or {}).items():
        c, o = (catalog or {}).get(sku) or {}, ours.get(sku) or {}
        lpz, on_shelf = c.get("list_price") or 0, int((stock or {}).get(sku, 0))
        # Counted from the trial's own start (cfg.since): the round's totals carry what expired long ago (yogurt: 12 bought,
        # 8 sold on 11-26 would have read as 4 unsold and the trial as over before it began).
        since, tb, tsold, last = float(cfg.get("since", 0)), 0, 0, 0
        try:
            for line in (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-4000:]:
                if sku in line and '"bought"' in line:
                    r = json.loads(line)
                    if r.get("type") == "supply" and r.get("status") == "bought" and r.get("ts", 0) >= since: tb += int(r.get("qty") or 0); last = max(last, r["ts"])
            tsold = sum(1 for ts_, sk, _g, _n in json.loads((root / "hq" / "cash_state.json").read_text(encoding="utf-8")).get("sold", []) if sk == sku and ts_ >= since)
        except (OSError, ValueError):
            pass
        stale = last and now - last > float(cfg.get("stop_hours", 48)) * 3600
        if not lpz or on_shelf > 0 or tb > tsold:
            if (on_shelf > 0 and stale) or (on_shelf == 0 and tb > tsold):
                skipped[sku] = f'trial over: bought {tb}, sold {tsold} since it began; ' + (f'unsold {int((now - last) / 3600)} h' if on_shelf else 'the rest expired')
            continue
        hi = int(min(float(cfg.get("max_unit_cost", 0)), lpz * 0.70))
        bands = [[int(lpz * C_UNDER), hi]]
        if hi <= bands[0][0] or total + hi > cap_window: continue
        total += hi
        for i in range(1):
            items.append({"sku": sku, "name": c.get("name"), "qty": 1, "want": 1, "bands": bands, "caps": {"A": hi, "B": hi}, "max_unit_cost": hi, "top_up": True,
                          "no_hold": True,                 # 11-28 09:44 the branch manager held this line as 'not a focus SKU': the owner's approval is not its to undo
                          "expected_unit_cost": int(lpz * 0.5), "market_median": med_of.get(sku), "sold_6h": 0, "expected_margin": None,
                          "why": f'trial (owner): one unit at {bands[0]}, never a C-priced quote; sold {tsold} of {tb} since it began'})
    # Forum-first buying (policy.stock.prebuy, owner 11-29): not what a customer missed at our counter an hour ago, but what
    # the market's customers ask the forum for now, on the shelf before they come. From hq/demand_radar.json: a food family we
    # hold none of, 5+ customers in six hours, not cooling (last 3 h at least half of the 3 h before), a SKU the market sells
    # (so there is a price), list <= 30,000, not on no_buy. Most asked first, then the longer shelf life. Two SKUs a window,
    # one unit each, under its own window and day limits. A unit that did not sell is not bought again for six hours.
    # The list is always written to the plan (prebuy_candidates); lines are added only when prebuy.on is true.
    pb, prebuy = st.get("prebuy") or {}, []
    try:
        rad = json.loads((root / "hq" / "demand_radar.json").read_text(encoding="utf-8"))
        rows_ = rad.get("families", []) if rad.get("updated", 0) > now - 3600 else []
    except (OSError, ValueError): rows_ = []
    try: pbs = set(json.loads((root / "hq" / "prebuy_state.json").read_text(encoding="utf-8")).get("skus", []))
    except (OSError, ValueError): pbs = set()
    last_b, day_spent = {}, 0
    try:
        for line in (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-4000:]:
            if '"bought"' in line:
                r = json.loads(line)
                if r.get("type") == "supply" and r.get("status") == "bought" and r.get("sku") in pbs:
                    last_b[r["sku"]] = max(last_b.get(r["sku"], 0), r.get("ts", 0))
                    if r.get("ts", 0) > now - 86400: day_spent += int(float(r.get("credits") or 0))
        sold_ = json.loads((root / "hq" / "cash_state.json").read_text(encoding="utf-8")).get("sold", [])
    except (OSError, ValueError): sold_ = []
    try: pdict = json.loads((root / "data" / "product_dict.json").read_text(encoding="utf-8")).get("skus", {})   # hq/product_dict.py
    except (OSError, ValueError): pdict = {}
    taken = set(st.get("no_buy") or []) | set(pb.get("exclude") or []) | set(focus) | set(st.get("trial_skus") or {}) | {i["sku"] for i in items}
    for r in rows_:
        if r.get("family") in (st.get("radar_held") or []): continue   # the owner held this family (milk, 11-28): prebuy bought two 24-packs on 11-29 before this line
        if r.get("kind") != "food" or r.get("our_units") or r.get("mismatch") or (r.get("people_6h") or 0) < int(pb.get("people_6h", 5)) \
                or (r.get("last_3h") or 0) < 0.5 * (r.get("prev_3h") or 0): continue
        for c in (r.get("candidates") or [])[:1]:         # the SKU the market buys most; with that one barred the next is not what they ask for (tofu: a five-pack)
            sk, lpz = c.get("sku"), c.get("list_price") or 0
            # three market sales in a day, not one: a single sale at list price (a bun at 10,900) is not a market price
            if not ((c.get("sales_24h") or 0) >= int(pb.get("min_market_sales", 3)) and c.get("median_price_24h") and 0 < lpz <= 30000) or sk in taken or int((stock or {}).get(sk, 0)) > 0: continue
            # the dictionary's check before money goes out (owner 11-29): the product must be of the family the forum asked for,
            # and not a multi-pack when the customers ask for a small one (11-29: a five-pack of tofu, two 24-packs of milk)
            e = pdict.get(sk) or {}
            small = sum(n for w, n in (r.get("spec_words") or {}).items() if w in ("소량", "소포장", "낱개", "작은", "미니", "1인", "한 팩", "한팩"))
            if pdict and (r["family"] not in (e.get("families") or []) + (e.get("group") or []) or (e.get("bulk") and small >= 3)):
                skipped[sk] = f'prebuy: the dictionary does not pass it ({"a pack of %s while %s customers asked for a small one" % (e.get("units"), small) if e.get("bulk") and small >= 3 else "not of the family " + r["family"]})'; continue
            if sk in last_b and now - last_b[sk] < 6 * 3600 and not any(k == sk and ts_ > last_b[sk] for ts_, k, _g, _n in sold_): continue
            hi = int(min(lpz * 0.70, 0.95 * (c["median_price_24h"] * REF * 0.99 - 210) - GAS_SHARE))
            if hi > int(lpz * C_UNDER):
                prebuy.append({"sku": sk, "name": str(c.get("name"))[:40], "family": r["family"], "people_6h": r["people_6h"], "people_now": r.get("people_now"),
                               "shelf_hours": c.get("shelf_hours"), "list_price": lpz, "market_median": c["median_price_24h"], "market_sales_24h": c["sales_24h"],
                               "band": [int(lpz * C_UNDER), hi]})
                taken.add(sk)
            break
    prebuy.sort(key=lambda x: (-x["people_6h"], -(x["shelf_hours"] or 0)))
    spent_pb = 0
    for x in (prebuy if pb.get("on") else []):
        hi = x["band"][1]
        if sum(1 for i in items if str(i.get("why", "")).startswith("prebuy")) >= int(pb.get("skus_per_window", 2)): break
        if spent_pb + hi > int(pb.get("max_per_window", 25000)) or day_spent + spent_pb + hi > int(pb.get("max_per_day", 150000)) or total + hi > cap_window:
            skipped[x["sku"]] = f'prebuy: over the window or day limit (day {day_spent + spent_pb:,} of {int(pb.get("max_per_day", 150000)):,})'; continue
        spent_pb += hi; total += hi; pbs.add(x["sku"])
        items.append({"sku": x["sku"], "name": x["name"], "qty": 1, "want": 1, "bands": [x["band"]], "caps": {"A": hi, "B": hi}, "max_unit_cost": hi, "top_up": True, "no_hold": True,
                      "expected_unit_cost": int(x["list_price"] * 0.5), "market_median": x["market_median"], "sold_6h": 0, "expected_margin": None,
                      "why": f'prebuy (forum): {x["people_6h"]} customers asked for {x["family"]} in six hours and we hold none; one unit at {x["band"]}, never a C-priced quote'})
    if pb.get("on"): (root / "hq" / "prebuy_state.json").write_text(json.dumps({"skus": sorted(pbs)}), encoding="utf-8")
    # 12-09 19:4x (diagnosis: push trials were 0 lines because focus mode skipped this loop): in focus, while the push is on,
    # only an asked-for food whose word names exactly one catalog food SKU goes through (no 사과·가자미·우유, not on no_buy)
    food_names = [str((v or {}).get("name") or "") for v in (catalog or {}).values() if (v or {}).get("kind", "food") == "food"]
    focus_trial = lambda t: any(w in str(t.get("name")) and sum(w in n for n in food_names) == 1 for w in wanted) \
        and not any(b in str(t.get("name")) for b in BANNED_WORDS) and t["sku"] not in (st.get("no_buy") or [])
    for t in (ranked if (push or not focus) else []):
        if focus and not focus_trial(t): continue
        lp = t.get("list_price") or 0
        if t["sku"] in (st.get("no_buy") or []):         # policy.stock.no_buy: sold at or under cost on this market (owner's rule: cash first)
            why(t, 'no_buy (policy): the market sells it at or under what it costs'); continue
        if t.get("kind") != "food" or not lp or lp > 30000 or t["sku"] in held \
                or (t["sold"] < MIN_SOLD and t["sku"] not in sold_out and t["sku"] not in selling):   # proven here: the market count does not gate it (11-26: Kona coffee, sold out here, fell out at 4 market sales)
            why(t, 'held (A/B on the shelf at depth) or not food / over 30,000 / too few market sales'); continue
        max_unit_cost = int((t["median_price"] * REF * 0.99 - 210 - GAS_SHARE) / 1.10)   # our floor <= our target price
        mine = ours.get(t["sku"]) or {}
        expect = int(mine["cost_sum"] / mine["cost_qty"]) if mine.get("cost_qty") else int(lp * 0.55)   # what we paid; else 55% of list
        if expect * 0.92 > max_unit_cost:
            why(t, 'no margin even at a good draw (cost against the market median)'); continue                                                     # no margin even at a good draw; the supply tool
        # refuses any quote above max_unit_cost, so a plan line never costs more than a look. (11-25 19:20-19:30: the
        # test was "60% of list > max" and it dropped eggs and kimchi, our two best sellers, while eggs were at 0.)
        margin = int(t["median_price"] * REF * 0.99 - 210 - expect - GAS_SHARE)   # at our price: 3% under the median
        if margin < (MIN_MARGIN // 2 if t["sku"] in sold_out or t["sku"] in selling else MIN_MARGIN):   # proven here: half the bar
            why(t, 'margin under the bar'); continue                                                     # sells, but leaves too little (cheap items)
        asked = next((w for w in wanted if w in str(t.get("name")) or w in str(t.get("category"))), None)
        new_ok = st.get("new_skus", True) or any(c in (t.get("category") or "") for c in st.get("new_sku_categories") or []) \
            or (asked is not None and trials < trial_max and (stock or {}).get(t["sku"], 0) == 0 and t["sku"] not in ours)
        if not new_ok and t["sku"] not in sold_out and t["sku"] not in selling:
            why(t, 'new SKUs are off'); continue                                                     # HQ: no new SKUs until sales are normal
        d = depth_of(t["sku"])
        n = min(qty, d - have[t["sku"]]) if t["sku"] in selling else min(d, 4) if t["sku"] in sold_out else qty
        proven = t["sku"] in sold_out or t["sku"] in selling
        if proven and rate:
            r, hours = rate.get(t["sku"], 0), 4 if 0 < shelf.get(t["sku"], 0) <= 24 else 6
            sellable = have.get(t["sku"], 0)                                          # A and B units only (C is taken off above)
            need = math.ceil(r * hours - sellable) if r else (1 if sellable <= 0 and shelf.get(t["sku"], 0) > 24 else 0)   # no A/B sale in a day: one unit to ask the market again, never of what keeps a day
            if t["sku"] in core: need = max(need, 2 - sellable)
            if need <= 0:
                why(t, 'the A/B shelf already covers the next hours of demand'); continue                                 # the shelf already covers what should sell
            if 0.85 * avg_net.get(t["sku"], t["median_price"] * REF * 0.96 - 210) - expect - GAS_SHARE <= 0:
                why(t, 'does not pay with one unit in four drawn at C'); continue                                 # with one unit in four drawn at grade C, it does not pay
            n = min(n, need)
        f = family(t["name"])
        if f:                                            # the family's units on the shelf and already in this plan count
            room = d - fam.get(f, 0)
            if room <= 0:
                why(t, 'family already at depth'); continue
            n = min(n, room)
            fam[f] = fam.get(f, 0) + n
        if len(held) + len(selling) + len(items) >= max_skus + (t["sku"] in selling):
            break
        is_trial = bool(asked) and t["sku"] not in ours and t["sku"] not in sold_out and t["sku"] not in selling
        if push and is_trial:
            n = 1
            if trial_spend + expect > 40000:
                why(t, "push trial budget 40,000 used"); continue
            trial_spend += expect
        if total + expect * n > cap_window:
            why(t, "over this window's budget"); continue                                     # over this window's budget: a cheaper line further down may still fit
        total += expect * n
        items.append({"sku": t["sku"], "name": t["name"], "qty": n, "max_unit_cost": max_unit_cost,
                      # top_up: the supply tool skips an SKU it holds unless this is set (C units on the shelf made it skip 74 lines in
                      # 3 h on 11-26). 11-26 23:45-11-27 04:00 this comment sat inside the line above and swallowed max_unit_cost:
                      # the tool refused every line and nothing was bought for four hours.
                      "top_up": t["sku"] in selling or (stock or {}).get(t["sku"], 0) > 0,
                      "expected_unit_cost": expect, "market_median": t["median_price"], "sold_6h": t["sold"], "expected_margin": margin,
                      "why": "rebuy: sold out here" if t["sku"] in sold_out else "top up: sells here" if t["sku"] in selling
                      else f"trial: {wanted[asked]} asks for {asked!r} we could not serve" if asked and t["sku"] not in ours
                      else "new: sells often at other shops"})
        if asked and t["sku"] not in ours and t["sku"] not in sold_out and t["sku"] not in selling: trials += 1
    # 11-30 00:25: windows with 17 quote lines (18:40, 00:00) got 429 on the last 5-7 (the supply tool's one retry does not
    # help: the market answers about 10-12 quotes a window). At most max_quotes_per_window lines, the empty-shelf ones first;
    # the rest wait for the next window instead of failing.
    # 11-30 (diagnosis, owner's '꾸준히 관리'): our purchases against the ledger and against every payment a killed tool reported,
    # before each plan; a mismatch (or one already on file) holds buying until someone looks (hq/supply_recon.py).
    try:
        import supply_recon
        rec = supply_recon.run(root, now)
    except Exception as e:
        rec = {"ok": None, "why": f"{type(e).__name__}"}
    hold_p = root / "hq" / "buy_hold.json"
    if hold_p.exists():
        why = json.loads(hold_p.read_text(encoding="utf-8")).get("why", "buy_hold")
        for i in items: skipped.setdefault(i["sku"], f"buy hold: {why}")
        items = []
    qmax = quote_limit(root, now, int(st.get("max_quotes_per_window", 8)))
    # 12-01 09:30: eggs and kimchi, our two best sellers, had no line behind the empty-shelf lines and the 8 quotes. 10:20 (tiers):
    # A under its floor, then B and the rest of A, then C and untiered lines, then STOCK-20; inside a rank, what we sold most
    # in six hours, then an empty shelf. Above 0.9 of six-hour sales spent, rank 2-3 lines go; above 1.0, all but rank 0.
    ours6 = lambda k: int((judgment.get(k) or {}).get("sold_6h") or 0)
    items = sorted(items, key=lambda i: (i.get("rank", 2), -ours6(i["sku"]), i.get("min_b_hours", 4) != 2))
    mrows = metric_rows(root)
    last_inv = inv_live(mrows, bought_rows(root), now)   # 12-04: plus what was bought after the row
    ratio6 = adj_ratio(bought6, rev6, last_inv, inv_at(mrows, now - 6 * 3600))   # 16:3x: less the shelf's growth
    kept = cash_cut(items, ratio6, tiers)
    cash_why = boost_off(root, {"stop_spend_ratio": 1e9, "revert_cash": float(tiers.get("stop_cash", -50000))}, now) if tiers else ""
    kept = money_stop(kept, cash_why)
    exc_planned, leads_now, tgt_on, tgt_hi = 0, {}, False, 140000
    safe_low = set()                                      # 12-09: core-7 SKUs under their safety stock (set in the targets block)
    st_fz = {}                                            # 12-07: the skip label below reads its targets even when the block fails
    try:                                                  # 15:5x: stock over 140,000 -> the A floor only (back under 130,000)
        fz_p = root / "hq" / "freeze_state.json"
        fzs = json.loads(fz_p.read_text(encoding="utf-8")) if fz_p.exists() else {}
        was_fz, flips = fzs.get("on", False), [t for t in fzs.get("flips", []) if t > now - 3 * 3600]
        import core_floor                                  # 12-13 (owner via diagnosis): 5kg over two bags counted apart; all stock over 340,000 freezes
        inv_fz, inv_over = core_floor.inv_for_line(last_inv, int((judgment.get(core_floor.RICE) or {}).get("ab_on_shelf") or 0))
        # diagnosis 16:1x: more than 2 flips in 3 hours -> release only under 120,000
        fz = stock_freeze(inv_fz, was_fz, lo=120000 if len(flips) > 2 else 130000)
        tgt_on = load_flags(root / "hq" / "flags.json")["inventory_target"]
        if tgt_on: fz, tgt_hi = target_line(inv_fz, was_fz, cash_round, **({"hi": 160000, "lo_gap": 20000} if push else {}))   # 12-14 11:3x (diagnosis): 220k -> 160k on the last day (6h sales fell above 160k)   # 12-09 push: 220k, release 200k   # per-item targets: 180k (140k under +300k cash), release 165k
        if inv_over: fz = True
        if inv_fz is None: fz = True                       # 12-04 (diagnosis): stock unknown (no metrics row in 40 min) -> frozen
        if fz != was_fz: flips.append(int(now))
        exc_since = fzs.get("exc_since") or int(now)
        st_fz = {"on": fz, "inv": inv_fz, "ts": int(now), "flips": flips, "lo": 120000 if len(flips) > 2 else 130000, "exc_since": exc_since}
        flags = load_flags(root / "hq" / "flags.json")
        if fz and flags["freeze"]:
            a_t = tiers.get("A") or {}
            floors = {k: int((a_t.get("floor_low") or {}).get(k, tier_floor(tiers, k))) for k in a_t.get("skus", [])}
            have_ab = {k: int((judgment.get(k) or {}).get("ab_on_shelf") or 0) for k in floors}
            pre_fz, kept = kept, freeze_lines(kept, have_ab, floors)
            # 12-14 11:3x (diagnosis): with the lower lines (160k / 200k) the core four keep their floor of 4 A/B through the freeze
            for i in pre_fz:
                if i["sku"] in core_floor.CORE4 and not any(k["sku"] == i["sku"] for k in kept):
                    lack = core_floor.FLOOR - int((judgment.get(i["sku"]) or {}).get("ab_on_shelf") or 0)
                    if lack > 0: kept.append(dict(i, qty=min(int(i["qty"]), lack), want=min(int(i.get("want") or i["qty"]), lack)))
            cash_why = cash_why or f"재고 원가 {inv_fz} > {tgt_hi if tgt_on else 140000:,}: A단 바닥만"
        # 19:5x (diagnosis) and 20:0x (owner '네, 지시해'): the official rank fell 2 -> 5 with cash at its best while eggs, 취나물 and
        # kimchi stood empty, cut by the freeze or by the ratio guard. Those three get one unit each, only at no A/B on the shelf,
        # at the B cap, at most 30,000 in six hours; money_stop still stops everything, supply still holds the window's 75,000.
        # 13주차 1): the exception is now the stockout rule over the six core SKUs (core_lines); the flag still switches it
        exc = CORE6 if flags["stockout_exception"] and not tgt_on else ()   # per-item targets take the core six to target, no room
        if tgt_on and not fz and not str(cash_why).startswith("cash_round"):
            sold_rows = json.loads((root / "hq" / "cash_state.json").read_text(encoding="utf-8")).get("sold", [])
            rates = {}
            for x in sold_rows:
                if x[0] > now - 86400: rates[x[1]] = rates.get(x[1], 0) + 1 / 24
            pmap = {k: (v or {}).get("list_price") for k, v in (catalog or {}).items()}
            nm = {k: (v or {}).get("name") for k, v in (catalog or {}).items()}
            tg = item_targets(rates, set(CORE7), pmap)
            if TOFU in tg: tg[TOFU] = min(tg[TOFU], 2)   # 12-09: tofu keeps a day, at most 2 on the shelf
            # 12-10 08:3x: our own 24 h sales gave the apple trial's SKU (no_buy) a target line of its own; the trial line (1 unit) stays
            tg = {k: v for k, v in tg.items() if k not in (st.get("no_buy") or []) and not any(b in str(nm.get(k, "")) for b in BANNED_WORDS)}
            safe_low = {k for k in CORE7 if int(have.get(k, 0)) < safety_min(k, rates.get(k))}
            mcaps = {}
            if flags.get("range_expand"):                   # market-sold SKUs we never carried (C quotes still refused, break-even caps)
                # 16:5x: a SKU our own sales already judged slow and dear (씻어나온쌀) is not brought back by the market's count
                try: mt, mcaps = market_targets(json.loads((root / "data" / "prices.json").read_text(encoding="utf-8")).get("skus"), catalog,
                                                list(st.get("no_buy") or []) + [k for k in rates if k not in tg], tg)
                except (OSError, ValueError): mt = {}
                tg.update(mt); st_fz["range_expand"] = mt
            # 12-13 10:4x (diagnosis): '생선 반찬' asked again and again (김순화 06:48 and others); 자반고등어 B to 3 on the shelf, caps as before
            tg["G82c2dc86"] = max(int(tg.get("G82c2dc86") or 0), 3)
            tg["G02f9f99c"] = max(int(tg.get("G02f9f99c") or 0), 2)   # 12-14 16:3x (diagnosis): 취나물 6h sales 0 came from the 12:13-14:52 stop; target 2, not 4
            new = []
            for k, lack, zero, ratio in target_lacks(tg, have):
                o = ours.get(k) or {}
                paid = {"B": {"cap": int(o["cost_sum"] / o["cost_qty"])}} if int(o.get("cost_qty") or 0) >= 3 else None
                ln = next((i for i in items if i["sku"] == k), None) or core_line(k, nm.get(k), pmap.get(k), cstate.get(k) or paid or mcaps.get(k))
                if ln: new.append(dict(ln, range=k in mcaps, qty=min(2, lack), want=lack, tier=tier_of(tiers, k, expired6), zero=zero, lack_ratio=round(ratio, 2), rank=0 if (zero and k in CORE6) or k in safe_low else 0.4 if zero else 1,
                                       no_hold=zero or k in CORE6 or rates.get(k, 0) * 24 >= 5))   # 12-04 03:43 쌀2kg, 08:05 커피 (24h 7): core or 5+ sold in 24 h is not held
            # rank 0: a core SKU at zero passes the ratio guard, as the stockout exception did (owner 12-02 20:0x '네, 지시해')
            # 12-03 20:4x: the 새청무 C trial (flags c_trial_rice5): a C unit may be bought on its line under c_trial_cap
            rz = (int(fzs.get("rice5_zero_runs") or 0) + 1) if int(have.get("G08f8a849", 0)) <= 0 else 0
            st_fz["rice5_zero_runs"] = rz
            if flags.get("c_trial_rice5"):
                try:
                    cs6 = sum(float(r.get("credits") or 0) for r in map(json.loads, (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-4000:])
                              if r.get("type") == "supply" and r.get("status") == "bought" and r.get("sku") == "G08f8a849" and "C" in (r.get("grades") or []) and r.get("ts", 0) > now - 6 * 3600)
                    cm = ((json.loads((root / "data" / "prices.json").read_text(encoding="utf-8")).get("skus") or {}).get("G08f8a849") or {}).get("C", {}).get("median")
                except (OSError, ValueError): cs6, cm = 1e9, None
                ccap = c_trial_cap(rz, int(c_units.get("G08f8a849", 0)), cs6, cm)
                st_fz["c_trial"] = {"zero_runs": rz, "c_on_shelf": int(c_units.get("G08f8a849", 0)), "c_spent6": int(cs6) if cs6 < 1e9 else None, "c_median": cm, "cap": ccap}
                if ccap: new = [dict(x, c_ok=ccap) if x["sku"] == "G08f8a849" else x for x in new]
            if flags.get("apple_trial"):                    # 12-04: the 사과 trial, one unit, B <= 4,300 / A <= 5,400, never C (supply refuses C)
                try:
                    bk = [json.loads(l) for l in (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-6000:] if APPLE in l]
                    lb = max([float(r["ts"]) for r in bk if r.get("type") == "supply" and r.get("status") == "bought"] or [0]) or None
                    sa = any(x[1] == APPLE and lb and x[0] > lb for x in sold_rows)
                except (OSError, ValueError): lb, sa = None, False
                ok = apple_ok(have.get(APPLE, 0), lb, sa, now)
                st_fz["apple_trial"] = {"ok": ok, "last_buy": int(lb) if lb else None, "sold_after": sa}
                ln = core_line(APPLE, nm.get(APPLE), pmap.get(APPLE), {"B": {"cap": 4300}, "A": {"cap": 5400}}) if ok else None
                if ln: new.append(dict(ln, qty=1, want=1, range=True, rank=1, no_hold=False, why="12-04 사과 시험 1개"))
            kept = cash_cut(new, ratio6, tiers)             # the ratio guard stays above the targets
            st_fz.update(targets=tg, target_line=tgt_hi)
        # 21:5x (diagnosis): only what exception lines bought counts (supply logs exc on them), not every buy of the three SKUs
        try: room = core_room(now) - sum(float(r.get("credits") or 0) for r in map(json.loads, (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-4000:])
                                if r.get("type") == "supply" and r.get("status") == "bought" and r.get("exc") and r.get("ts", 0) > now - 6 * 3600)
        except (OSError, ValueError): room = 0
        if not str(cash_why).startswith("cash_round") and exc:
            sold_rows = json.loads((root / "hq" / "cash_state.json").read_text(encoding="utf-8")).get("sold", [])
            names = {k: (v or {}).get("name") for k, v in (catalog or {}).items()}
            picks = {d: core_pick(d, CORE_GROUPS[d], names, sold_rows, ours, now) for d in exc}
            sold24 = {}
            for x in sold_rows:
                if x[0] > now - 86400 and x[2] in ("A", "B"): sold24[x[1]] = sold24.get(x[1], 0) + 1
            # 23:1x: the shelf count is have (the public shelf less C units), so tofu without a judgment is counted too
            mins = {k: core_min(sold24.get(k, 0)) for k in picks.values()}
            extra = [core_line(k, names.get(k), ((catalog or {}).get(k) or {}).get("list_price"), cstate.get(k)) for k in mins if all(i["sku"] != k for i in items)]
            blocked = []
            kept, room, exc_planned = core_lines(items + [x for x in extra if x], kept, {k: int(have.get(k, 0)) for k in mins}, mins, room, blocked=blocked)
            if blocked:                                   # 23:4x (diagnosis): how often the six-hour limit stops a core SKU, for the 02:10 verdict
                with open(root / "hq" / "core_blocked.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps({"ts": int(now), "skus": blocked, "room": int(room), "need": {k: [mins[k], int(have.get(k, 0))] for k in blocked}}) + "\n")
            st_fz["core_min"] = {k: [mins[k], int(have.get(k, 0))] for k in mins}
            if room < 3000: st_fz["core_stop"] = f"품절 방지 {core_room(now):,}/6시간 소진: 보고 대상"
        # 12-03 (diagnosis): a customer who asked twice for something we sell gets it on the next window, one unit, after the core
        try:
            vis = [json.loads(l) for l in (root / "data" / "visits.jsonl").read_text(encoding="utf-8").splitlines()[-3000:]]
            pdsk = json.loads((root / "data" / "product_dict.json").read_text(encoding="utf-8")).get("skus") or {}
            for k, who in (repeat_leads(vis, pdsk, ours, now) if not str(cash_why).startswith(("cash_round", "재고 원가")) else {}).items():   # money stop and freeze first
                if k in CORE6 or k in (st.get("no_buy") or []) or len(leads_now) >= 2 or int(have.get(k, 0)) > 0 or any(x["sku"] == k for x in kept): continue   # two a window; never a no_buy SKU (16:5x 쌈채소)
                o = ours.get(k) or {}                     # no market price in 24 h (다담 된장): what we paid on average, 3+ buys
                paid = {"B": {"cap": int(o["cost_sum"] / o["cost_qty"])}} if int(o.get("cost_qty") or 0) >= 3 else None
                ln = next((i for i in items if i["sku"] == k), None) or core_line(k, (pdsk.get(k) or {}).get("name"), (pdsk.get(k) or {}).get("list_price"), cstate.get(k) or paid)
                if ln: kept.append(dict(ln, qty=1, want=1, rank=0.6, no_hold=True, lead_for=who)); leads_now[k] = who
            st_fz["leads"] = leads_now
        except (OSError, ValueError, KeyError): pass
        kept.sort(key=lambda i: i.get("rank", 2))         # A floor, then the exception, then the rest: the window's money in that order
        st_fz["exc_room"] = int(room)
        fz_p.write_text(json.dumps(st_fz), encoding="utf-8")   # 19:5x: written every run, with the inv_cost the decision used
    except (OSError, ValueError, IndexError):
        pass
    kept_skus = {i["sku"] for i in kept}
    for i in items:
        if i["sku"] not in kept_skus:
            skipped.setdefault(i["sku"], f"현금 멈춤: {cash_why}" if cash_why.startswith(("cash_round", "재고 원가")) else (f"현금: 6시간 매입/매출 {ratio6:.2f}, 단 {i.get('tier') or '없음'} 줄을 먼저 끊음" if ratio6 > float((tiers or {}).get("cut_c_ratio", 0.9)) else (f"목표 채움: 진열 {int(have.get(i['sku'], 0))}/{int((st_fz.get('targets') or {})[i['sku']])}" if int((st_fz.get('targets') or {}).get(i['sku'], 0) or 0) and int(have.get(i['sku'], 0)) >= int((st_fz.get('targets') or {})[i['sku']]) else "목표 수량 밖: 24시간 판매로 잡힌 목표가 0")))   # 12-07 02:3x: 쌀2kg at 3/3 read as a gap on the board   # 12-05: the cash label showed even under 0.9
    items = kept
    items, dropped = quote_order(items, quote_rows(root, now), have, now, lead=set(leads_now))
    for k in dropped: skipped.setdefault(k, "견적 낭비: 최근 3번 연속 단가 상한 초과, 1시간 견적 쉼")
    items = one_unit_core(items)                          # 12-03: core six as one-unit quotes (a C in a pair refuses both)
    items = round_robin(items)
    items = reserve_new(items, qmax, now)                 # 12-03 15:4x: three of the window's quotes for the new SKUs, in turn
                              # 11-30 14:25: one quote for every SKU before a second for any (kimchi and
                                                          # mackerel, market top sellers, got none while eggs and 취나물 took 4 each)
    ly = low_yield(quote_rows(root, now, 6), judgment)   # 12-05 13:3x: lines that only draw C or over-cap give their quote away
    for i in items:
        if i["sku"] in ly: skipped.setdefault(i["sku"], "6시간 수율 낮음: 상한 초과·C만, 견적을 잘 사는 품목에 넘김")
    items = [i for i in items if i["sku"] not in ly]
    items = hot_pair(items, judgment)                     # 12-05 08:1x: morning rush, two draws for the top sellers
    items = qty2_default(items, judgment, inv=last_inv, big_inv=200000 if push else 160000, shelf={k: (v or {}).get("shelf_hours") for k, v in (catalog or {}).items()})  # 12-05 16:5x/17:0x: 2+ sold in 6 h -> one bundle line (2-4); 12-09 push: bundles over 2 up to 200k
    if push: items = b_cap_up(items, judgment, med_of, price_sheet)
    items = quote_size(items)
    # 12-10: a core SKU priced by our own sales (own_top) has no market B median, so the B cap would go unchecked: ours stands in
    own_b = {k: {"B": {"median": int(statistics.median(v))}} for k in own_priced
             for v in [[int(x[3]) for x in own_sold if x[1] == k and x[2] == "B" and x[0] > now - 6 * 3600]] if len(v) >= 3}
    items = own_a_cap(b_cap_market(items, judgment, {**(price_sheet or {}), **own_b}), own_priced, own_sold, now)
    for i in items:                                       # 12-09 owner '승인': tail SKUs (profit under gas) only when a customer asked
        if i["sku"] in TAIL_ASK_ONLY and "시험" not in str(i.get("why") or "") and "trial" not in str(i.get("why") or ""):
            skipped.setdefault(i["sku"], "꼬리 품목: 이익이 송금 가스보다 작음, 손님 요청 때만 매입")
    items = [i for i in items if i["sku"] not in TAIL_ASK_ONLY or "시험" in str(i.get("why") or "") or "trial" in str(i.get("why") or "")]   # 12-09 owner '승인': B cap follows the current market down, always    # 12-09 push: B cap +4% on SKUs that sold 4+ in 6 h, only with 10% margin left
    # 12-05 16:2x (owner '물건이 없다. 확보해', via diagnosis): a hot SKU's second (qty-2) line pushed the first line of empty SKUs
    # (연두부, 된장, 생수) out of the 12 quotes. Empty SKUs' first lines now come before any second line.
    empty_first = lambda i: not i.get("pair") and (int((judgment.get(i["sku"]) or {}).get("ab_on_shelf") or 0) == 0 or i["sku"] in safe_low)   # 12-09: core 7 under safety stock too
    # 12-06 09:5x (diagnosis): the window's money goes in this order; an empty core SKU (새청무) comes before an empty other one
    # 12-11 01:5x (diagnosis): inside each group, more sold in 6 h per credit of one unit first, so one big pair (새청무 x2,
    # 26,731 of a 29,068 window) no longer spends the window before 쌀2kg; supply's fit_qty shrinks a late line to the money left
    turn = lambda i: -ours6(i["sku"]) / max(1, int(i.get("expected_unit_cost") or i.get("max_unit_cost") or 1))
    items = sorted([i for i in items if empty_first(i) and i["sku"] in CORE6], key=turn) + sorted([i for i in items if empty_first(i) and i["sku"] not in CORE6], key=turn) \
        + sorted([i for i in items if not empty_first(i)], key=turn)   # stable: a SKU's second line stays after its first
    e2 = [i for i in items if i.get("egg2")]                     # 12-12: the second egg line right behind the first
    if e2:
        items = [i for i in items if not i.get("egg2")]
        at = next((n for n, i in enumerate(items) if i["sku"] == EGG2), None)
        items = items if at is None else items[:at + 1] + e2[:1] + items[at + 1:]
    # (was) items = [i for i in items if empty_first(i) and i["sku"] in ir order
    nlines = qmax - retry_room([i for i in items[:qmax] if not i.get("second")], judgment, qmax)   # 12-04 20:4x: room for supply's second quotes, total stays qmax
    for i in items[nlines:]: skipped.setdefault(i["sku"], f"quote limit: {qmax} quotes a window, {qmax - nlines} kept for second quotes")
    # 12-05 07:4x (diagnosis): a place kept for a second quote went unused at 07:24; supply quotes these two in what is left
    backup = [dict(i, backup=True) for i in items[nlines:nlines + 2]]
    try:                                                  # 12-10 19:3x (diagnosis approval): tail SKUs, one unit, in the quotes left over
        s24 = json.loads((root / "hq" / "market_state.json").read_text(encoding="utf-8")).get("sales24", [])
        tail_cost = sum(int(n) * exp_cost(k, ((catalog or {}).get(k) or {}).get("list_price") or 0) for k, n in (stock or {}).items() if k not in CORE7 and int(n) > 0)
        vis = [json.loads(l) for l in (root / "data" / "visits.jsonl").read_text(encoding="utf-8").splitlines()[-3000:] if l.strip()]
        tails = [] if str(cash_why).startswith(("cash_round", "재고 원가")) else tail_lines(s24, ours, catalog, stock or {}, price_sheet or {}, st.get("no_buy") or [], tail_cost,
                                                                                              asked=exact_asks(vis, catalog, now))
        backup += [dict(t, backup=True) for t in tails if all(b["sku"] != t["sku"] for b in backup + items)]
    except (OSError, ValueError) as e: print(f"[marketing] tail lines skipped: {type(e).__name__}: {e}")
    items = items[:nlines]
    # 12-01 12:35 (diagnosis asked how 75,000 holds): the window's check above uses estimated costs, and the supply tool only
    # knows max_total_credits (window + STOCK-20 room, 85,044). At their caps the window's lines could take 78,563. So the
    # lines the window pays for are kept, in order, only while their caps add up to 75,000: a hard limit, not an estimate.
    # 13:3x (owner '네, 반영해'): the 12:35 cut at caps x qty kept 4 lines (새청무 3 at caps 39,501, really ~31,500). Now the plan
    # counts expected costs and the supply tool stops a window line once what the window really paid would pass max_window_credits.
    # 12-04 11:1x (diagnosis): a unit we buy must sell at the market median without going under our floor. Held for SKUs with
    # A/B on the shelf; an empty core SKU keeps the owner's stockout break-even cap (11-29 '품절 주력만 손익분기 상한').
    for i in items + backup:
        if int(have.get(i["sku"], 0)) > 0 and i.get("caps") and not i.get("c_ok"):
            med = {g: ((price_sheet.get(i["sku"]) or {}).get(g) or {}).get("median") for g in ("A", "B")}
            i["caps"] = clamp_caps(i["caps"], {g: v for g, v in med.items() if v})
            i["max_unit_cost"] = max(i["caps"].values())
    try:                                                  # 12-05 15:4x: the cap step test (owner '네, 시작')
        cs_st = json.loads((root / "hq" / "cap_step.json").read_text(encoding="utf-8"))
        frz = bool(json.loads((root / "hq" / "freeze_state.json").read_text(encoding="utf-8")).get("on"))
        brows = [json.loads(l) for l in (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-6000:] if '"cap_step"' in l]
        step_n, step_f, step_x = cap_factor(cs_st, brows, frz)
        for i in items + backup:
            if step_f > 1 and i["sku"] in STEP_SKUS and i.get("caps") and not i.get("c_ok"):
                i["old_caps"], i["cap_step"] = dict(i["caps"]), step_n
                i["caps"] = {g: int(c * step_f) for g, c in i["caps"].items()}
                i["max_unit_cost"] = max(i["caps"].values())
        cs_st.update(last={"ts": int(now), "factor_used": step_f, "extra": step_x, "frozen": frz})
        (root / "hq" / "cap_step.json").write_text(json.dumps(cs_st, ensure_ascii=False), encoding="utf-8")
    except (OSError, ValueError): pass
    try: caps_p.write_text(json.dumps(cstate, ensure_ascii=False), encoding="utf-8")
    except OSError: pass
    return {"generated_at": int(now), "valid_seconds": 2400, "by": "HQ marketing rule (no model)", "max_quotes": qmax, "backup": backup,
            "push": push, "retry2_extra": ["G5c96ee78", "G02f9f99c"] if push else [],   # 12-09 push: a C on these core lines gets one qty-2 requote (supply retry2)
            "focus": focus, "judgment": judgment, "skipped": {**{k: f'{str((catalog or {}).get(k, {}).get("name"))[:18]}: ' + ("not a focus SKU: the shelf is sold, nothing new is bought" if focus else "not in the six-hour market sales sheet") for k in (sold_out | set(selling))
                             if k not in skipped and all(i["sku"] != k for i in items)}, **{k: v for k, v in skipped.items() if all(i["sku"] != k for i in items)}},
            "max_total_credits": cap_window + int(ex_planned) + int(exc_planned), "max_window_credits": min(int(base_cap), cap_window + int(exc_planned), line_room(tgt_hi if tgt_on else None, last_inv)), "replenish": replenish, "mixed_quote_sum": load_flags(root / "hq" / "flags.json")["mixed_quote_sum"], "stock20_planned": int(ex_planned), "revenue_6h": int(rev6), "bought_6h": int(bought6), "spend_ratio": spend_ratio, "cash_round": int(cash_round),
            "core": sorted(core), "projection": {"market_trend": round(trend, 2), "demand_in_6h": int(potential), "may_spend_6h": int(spend_ratio * potential),
                           "already_spent_6h": int(bought6), "this_plan": int(total), "shelf_can_bring_6h": int(servable), "cash_round_in_6h": int(cash_round + servable - total)}, "max_stock_cost": int(st.get("max_stock_cost", 600000)),
            "gap_seconds": 11, "held_by_ledger": sorted(held), "event_within_2h": bool(event), "depth": depth, "event_extra": extra,
            # safe mode (hq/lifeline.py): serving is broken and could not be put back; nothing is bought until it answers again
            "shelf_hours": {i["sku"]: (catalog or {}).get(i["sku"], {}).get("shelf_hours") for i in items + backup},   # supply: a B unit close to turning C is not bought
            "min_b_frac": float(st.get("min_b_frac", 0.55)),
            "safe_mode": (root / "hq" / "safe_mode.json").exists(), "prebuy_on": bool(pb.get("on")), "prebuy_candidates": prebuy, "prebuy_day_spent": day_spent, "items": [] if (root / "hq" / "safe_mode.json").exists() else items}


if __name__ == "__main__":
    main()
