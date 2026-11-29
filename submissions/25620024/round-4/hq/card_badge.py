#!/usr/bin/env python3
"""card_badge.py: the rank line on the shop's card, only when it is true and first (diagnosis 35 correction, 11-29).

Village time: one real hour is a village day (the market's SPEED=24), so 'this week' is the last 7 real hours. Every settle
of the public ledger in that window is counted by shop url (a sealed settle still shows its shop; it carries no SKU, so it
counts for the total only). The card says:
  [이번 주 판매 1위]          we sold more than every other shop
  [이번 주 ○○ 판매 1위]      else, a product family where we sold 5 or more and 2 more than the next shop
  nothing                     otherwise: no count, no 'N위'
Owner 11-29: the card may also say what is good about us, as long as it is true now: our three best sellers of the week, and
for those on the shelf, our price against the market's median for the same product and grade when ours is lower (2% or more).
Written to data/card_badge.json every 20 minutes (from marketing_prices.py); the card tool reads it, and ignores it after an hour.
"""
import json, sys, time, urllib.request
from pathlib import Path

WEEK = 7 * 3600


def decide(total, by_family, me):
    """total {shop: n}, by_family {family: {shop: n}} -> the badge text or ''."""
    others = [n for s, n in total.items() if s != me]
    if total.get(me, 0) > 0 and total.get(me, 0) > max(others or [0]): return "[이번 주 판매 1위]"
    best = None
    for fam, c in by_family.items():
        n, rest = c.get(me, 0), max([v for s, v in c.items() if s != me] or [0])
        if n >= 5 and n - rest >= 2 and (best is None or n > best[1]): best = (fam, n)
    return f"[이번 주 {best[0]} 판매 1위]" if best else ""


assert decide({"me": 40, "a": 126}, {"요거트": {"me": 3, "a": 3}}, "me") == ""                        # 6th of 25: nothing
assert decide({"me": 40, "a": 126}, {"요거트": {"me": 3, "a": 1}}, "me") == ""                        # first with 3: too few
assert decide({"me": 130, "a": 126}, {"계란": {"me": 9, "a": 1}}, "me") == "[이번 주 판매 1위]"       # first overall wins
assert decide({"me": 40, "a": 126}, {"계란": {"me": 8, "a": 5}}, "me") == "[이번 주 계란 판매 1위]"   # family: 8 against 5
assert decide({"me": 40, "a": 126}, {"계란": {"me": 8, "a": 7}}, "me") == ""                          # one ahead is not enough


def compute(root, market="https://market.ourolabs.ai", now=None):
    root, now = Path(root), now or time.time()
    get = lambda u: json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"user-agent": "amazone-hq-badge"}), timeout=30))
    ours = {str(u).rstrip("/") for u in json.loads((root / "data" / "settle_state.json").read_text(encoding="utf-8")).get("urls") or []}
    try:                                                  # the address we are listed at now: after a kit restart it is new and not yet in settle_state
        sh = get(f"{market}/api/shops"); ours |= {str(x.get("url")).rstrip("/") for x in (sh if isinstance(sh, list) else sh.get("shops", [])) if x.get("name") == "아마-ZONE"}
    except Exception: pass
    try: fam_of = {k: v.get("family") for k, v in json.loads((root / "data" / "product_dict.json").read_text(encoding="utf-8"))["skus"].items()}
    except (OSError, ValueError, KeyError): fam_of = {}
    last = int(json.loads((root / "hq" / "market_state.json").read_text(encoding="utf-8")).get("after", 0))
    after, total, by_fam, first_ts, mine = max(0, last - 9000), {}, {}, None, {}
    for _ in range(30):
        rows = get(f"{market}/api/ledger?after={after}"); rows = rows if isinstance(rows, list) else rows.get("entries", [])
        if not rows: break
        for x in rows:
            d = x.get("data") or {}
            if x.get("kind") != "settle" or not d.get("shop") or x.get("ts", 0) < now - WEEK: continue
            first_ts = first_ts or x.get("ts")
            shop = "me" if str(d["shop"]).rstrip("/") in ours else str(d["shop"]).rstrip("/")
            total[shop] = total.get(shop, 0) + 1
            if shop == "me" and d.get("sku"): mine[d["sku"]] = mine.get(d["sku"], 0) + 1
            f = fam_of.get(d.get("sku"))
            if f: by_fam.setdefault(f, {})[shop] = by_fam.setdefault(f, {}).get(shop, 0) + 1
        if len(rows) < 500: break
        after = rows[-1]["seq"]
    try: pd = json.loads((root / "data" / "product_dict.json").read_text(encoding="utf-8"))["skus"]
    except (OSError, ValueError, KeyError): pd = {}
    label = lambda k: ((pd.get(k) or {}).get("family") or "") + ((" " + pd[k]["spec"]) if (pd.get(k) or {}).get("spec") and (pd.get(k) or {}).get("family") else "")
    top = [k for k, _ in sorted(mine.items(), key=lambda kv: -kv[1]) if label(k).strip()][:3]
    top_line = ("이번 주 많이 팔린 것: " + " · ".join(label(k) for k in top) + ".") if top else ""
    price_bits = []
    try:                                                  # ours on the shelf now against the market's median, same product and grade
        shelf = json.loads((root / "app" / "live.json").read_text(encoding="utf-8")).get("stock", [])
        med = json.loads((root / "data" / "prices.json").read_text(encoding="utf-8")).get("skus", {})
        for k in top:
            for x in shelf:
                if x.get("grade") in ("A", "B") and pd.get(k, {}).get("name", "").startswith(str(x.get("name"))[:20]):
                    m = ((med.get(k) or {}).get(x["grade"]) or {}).get("median")
                    if m and x.get("price") and x["price"] <= 0.98 * m:
                        price_bits.append(f'{label(k)} {x["grade"]}등급 {int(x["price"]):,}크레딧(시장 같은 등급 중간값보다 {round(100 * (1 - x["price"] / m))}% 낮음)')
                    break
    except (OSError, ValueError): pass
    price_line = ("지금 " + ", ".join(price_bits[:2]) + ".") if price_bits else ""
    rank = 1 + sum(1 for s, n in total.items() if s != "me" and n > total.get("me", 0))
    out = {"updated": int(now), "badge": decide(total, by_fam, "me"), "rank": rank, "shops": len(total), "ours": total.get("me", 0),
           "leader": max(total.values()) if total else 0, "top_line": top_line, "price_line": price_line, "top": {k: mine[k] for k in top}, "window_from_ts": first_ts, "by": "hq/card_badge.py: ledger settles of the last 7 real hours (a village week)"}
    (root / "data" / "card_badge.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); a = ap.parse_args()
    print(compute(a.dir))
