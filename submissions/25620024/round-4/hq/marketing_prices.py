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
    for t in sorted(top.values(), key=lambda t: -t["n"])[:40]:
        c = catalog.get(t["sku"], {})
        rows.append({"sku": t["sku"], "name": t["name"], "category": (c.get("category") or "").split(">")[-1],
                     "list_price": c.get("list_price"), "kind": c.get("kind"), "sold": t["n"],
                     "median_price": int(statistics.median(t["amounts"])), "min_price": min(t["amounts"]),
                     "shops_selling": len(t["shops"])})
    ours = [s for s in state["sales"] if state["shops"].get(s["shop"]) == a.name]
    (hq / "market_summary.json").write_text(json.dumps(
        {"updated_at": int(now), "window_hours": a.hours, "market_sales": len(others), "our_sales": len(ours),
         "top": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[marketing] ledger at {after}; {len(others)} sales of other shops in {a.hours:g} h, {len(sheet)} SKUs priced, "
          f"our sales {len(ours)}")


if __name__ == "__main__":
    main()
