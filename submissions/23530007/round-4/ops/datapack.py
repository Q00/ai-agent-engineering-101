#!/usr/bin/env python3
"""The whole picture in one pack, built by code, for the director (the strategist role in ops/brain.py).

    .venv/bin/python ops/datapack.py         print the pack as JSON

User 11-25 20:30: the roles must see the whole data and judge the direction well. Before, each role saw a different
slice (the auditor a 3-hour diagnosis, the strategist current numbers) and none saw the day. The pack has:
  hourly_24h   per KST hour: market deals, ours, the top rival's, our share, our sales and gain (amount - fee - cost),
               visitors (customers we answered), offers and conversion, restock spend, expired cost, LLM $, and cash /
               stock / net worth at the hour's end
  shops        deals 1 h / 3 h / 24 h and shelf units by shop; cash of the top students (chain)
  products     the 15 SKUs the market sold most in 6 h: market and our units, the main rival's price, our offer, our stock
  stock        units and cost, by list-price band; dead cost (no sale in 24 h); cost expiring within 12 h
  agent        the agent's moves per hour (6 h) and what they were, LLM $ today by client
  goals, findings, open tasks, setting changes (12 h, with role and reason), the last investigation
"""
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402

KST = 9 * 3600


def hour(ts):
    return time.strftime("%m-%d %H", time.gmtime(ts + KST))


def build(cfg, ctx=None):
    import detect
    c = ctx or detect.Ctx(cfg)
    now = c.now
    me = c.me
    sd = cfg["state_dir"]
    cost_of = {o.get("unit"): int(o.get("cost") or 0) for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl")
               if o.get("t", 0) >= now - 30 * 3600}

    H = defaultdict(lambda: {"market": 0, "ours": 0, "by_shop": Counter(), "sales": 0, "gain": 0, "visitors": set(), "offers": 0,
                             "bought_units": 0, "restock": 0, "expired": 0, "llm": 0.0})
    for ts, w, d in c.settles:
        h = H[hour(ts)]
        h["market"] += 1
        h["by_shop"][w] += 1
        if w == me:
            amt = int(d.get("amount") or 0)
            h["ours"] += 1
            h["sales"] += amt
            h["gain"] += amt - amt // 100 - 210 - cost_of.get(d.get("unit"), 0)
    for o in c.real_offers:
        h = H[hour(o["t"])]
        h["offers"] += 1
        h["visitors"].add(o.get("who"))
    db = market_db.connect(cfg)
    try:
        for r in db.execute("select ts, data from ledger where kind='supply' and round>=4 and ts>=?", (now - 24 * 3600,)):
            d = json.loads(r["data"] or "null") or {}
            if d.get("shop") == me:
                H[hour(r["ts"])]["restock"] += int(d.get("total") or 0)
    finally:
        db.close()
    for ts, d in c.expired:
        if d.get("shop") == me:
            H[hour(ts)]["expired"] += int(d.get("cost") or 0)
    llm_today = Counter()
    for line in (cfg["dir"] / "logs" / "llm_usage.jsonl").read_text(encoding="utf-8").splitlines()[-4000:]:
        try:
            u = json.loads(line)
        except ValueError:
            continue
        t = u.get("ts") or 0
        if t >= now - 24 * 3600:
            H[hour(t)]["llm"] += float(u.get("cost_usd") or 0)
            llm_today[u.get("client")] += float(u.get("cost_usd") or 0)
    series = (market_db.metrics(cfg).get("networth") or {}).get("series") or []
    end_of = {}
    for ts, cash, stock, net in series:
        end_of[hour(ts)] = (cash, stock, net)
    hourly = []
    for k in sorted(H):
        h = H[k]
        rival = next(((w, n) for w, n in h["by_shop"].most_common() if w != me), (None, 0))
        cash, stock, net = end_of.get(k, (None, None, None))
        hourly.append({"hour": k, "market": h["market"], "ours": h["ours"], "rival": rival, "share": round(h["ours"] / h["market"], 3) if h["market"] else None,
                       "sales": h["sales"], "gain": h["gain"], "visitors": len(h["visitors"]), "offers": h["offers"],
                       "restock": h["restock"], "expired": h["expired"], "llm_usd": round(h["llm"], 2), "cash": cash, "stock": stock, "networth": net})

    shops = S.shop_share(cfg)
    cr = next((f for f in detect.cash_rank(c)), None) if True else None
    msold = Counter(c.sku(d) for ts, w, d in c.settles if ts >= now - 6 * 3600)
    ours6 = Counter(c.sku(d) for ts, w, d in c.settles if ts >= now - 6 * 3600 and w == me)
    match = ((c.params.get("price") or {}).get("match") or {})
    offer_r = defaultdict(list)
    for o in c.real_offers:
        if o.get("t", 0) >= now - 3 * 3600 and o.get("list"):
            offer_r[o.get("sku")].append(o["price"] / o["list"])
    held = c.shelf_now.get(me, {})
    products = [{"sku": s, "name": c.name(s), "market_6h": n, "ours_6h": ours6[s], "rival_price": (match.get(s) or {}).get("*"),
                 "our_offer": round(sum(offer_r[s]) / len(offer_r[s]), 3) if offer_r[s] else None, "we_hold": held.get(s, 0)}
                for s, n in msold.most_common(15)]

    inv = (S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}
    units = inv.get("units") or []
    band = lambda lp: "<5k" if lp < 5000 else "5-10k" if lp < 10000 else "10-25k" if lp < 25000 else "25k+"
    comp = defaultdict(lambda: [0, 0])
    for u in units:
        b = comp[band(int(u.get("list_price") or 0))]
        b[0] += 1
        b[1] += int(u.get("cost") or 0)
    sold24 = Counter(c.sku(d) for ts, w, d in c.settles if w == me)
    dead = sum(int(u.get("cost") or 0) for u in units if not sold24.get(u.get("sku")) and now - float(u.get("supplied_at") or now) > 6 * 3600)
    exp12 = sum(int(u.get("cost") or 0) for u in units if u.get("expires_at") and float(u["expires_at"]) - now < 12 * 3600)

    moves = Counter()
    kinds = Counter()
    for line in (cfg["dir"] / "logs" / "react.jsonl").read_text(encoding="utf-8").splitlines()[-1500:]:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if (r.get("ts") or 0) >= now - 6 * 3600:
            moves[hour(r["ts"])] += 1
            kinds[r.get("action")] += 1

    changes = []
    try:
        for line in (cfg["dir"] / "logs" / "params.jsonl").read_text(encoding="utf-8").splitlines()[-400:]:
            r = json.loads(line)
            if (r.get("ts") or 0) >= now - 12 * 3600 and r.get("path") != "price.match":
                changes.append({"at": hour(r["ts"]) + time.strftime(":%M", time.gmtime(r["ts"] + KST)), "role": r.get("role"),
                                "path": r.get("path"), "old": r.get("old"), "new": r.get("new"), "why": str(r.get("why"))[:160]})
    except (OSError, ValueError):
        pass
    import tasks as T
    inv_last = S.read_json(sd / "investigation.json", {}) or {}
    return {
        "now_kst": time.strftime("%m-%d %H:%M", time.gmtime(now + KST)),
        "goals": S.read_json(sd / "scorecard.json", {}),
        "experiments": __import__("experiments").summary(cfg),
        "hourly_24h": hourly,
        "shops": shops,
        "cash_rank": (cr or {}).get("evidence"),
        "products": products,
        "stock": {"units": len(units), "cost": sum(x[1] for x in comp.values()), "by_band": {k: {"units": v[0], "cost": v[1]} for k, v in comp.items()},
                  "dead_cost": dead, "expiring_12h_cost": exp12},
        "agent": {"moves_per_hour_6h": dict(sorted(moves.items())), "moves_6h": dict(kinds.most_common(10)),
                  "llm_usd_24h_by_client": {k: round(v, 2) for k, v in llm_today.items()}},
        "findings": [{k: f.get(k) for k in ("id", "severity", "title", "cause")} for f in (S.read_json(sd / "findings.json", {}) or {}).get("findings", [])],
        "open_tasks": [{k: t.get(k) for k in ("id", "text", "check", "tells")} for t in T.summary(cfg)["open"]],
        "setting_changes_12h": changes[-40:],
        "last_investigation": {k: inv_last.get(k) for k in ("at", "summary", "causes")},
        "params": c.params,
    }


if __name__ == "__main__":
    print(json.dumps(build(S.config()), ensure_ascii=False, indent=1, default=str))
