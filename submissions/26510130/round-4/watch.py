"""Read-only P&L view of one Round 4 shop from the public market ledger.

usage: python watch.py [shop_name]   (default kingsssik)
Prints what the shop bought, what it sold, the units still unsold, and its board rank.
"""
import collections
import sys
import time

import httpx

MARKET = "https://market.ourolabs.ai"
SHOP = sys.argv[1] if len(sys.argv) > 1 else "kingsssik"
c = httpx.Client(timeout=60)

entries, after = [], 0
while True:
    page = c.get(f"{MARKET}/api/ledger", params={"after": after}).json()
    if not page:
        break
    entries += page
    after = page[-1]["seq"]
    if len(page) < 500:
        break
r4 = [e for e in entries if e.get("round") == 4]

# settle entries name the shop by its URL; map every URL the shop joined with back to its name
urls = {e["data"].get("url") for e in r4 if e["kind"] == "join" and e["data"].get("name") == SHOP}
mine = lambda d: d.get("shop") == SHOP or d.get("shop") in urls

supplies = [e for e in r4 if e["kind"] == "supply" and mine(e["data"])]
settles = [e for e in r4 if e["kind"] == "settle" and mine(e["data"])]
t = lambda e: time.strftime("%m-%d %H:%M", time.localtime(e["ts"]))

print(f"== {SHOP}: bought")
bought_units = {}
for e in supplies:
    d = e["data"]
    for u in d.get("units") or []:
        bought_units[u] = (d["sku"], d["total"] / max(d["qty"], 1))
    print(f"  {t(e)}  {d['sku']}  x{d['qty']}  {d['total']:>8,} credits")

print(f"== {SHOP}: sold")
sold_units = set()
for e in settles:
    d = e["data"]
    if d.get("unit"):
        sold_units.add(d["unit"])
    print(f"  {t(e)}  {d.get('name', d.get('sku', '?'))[:24]:24s} grade {d.get('grade')}  {d.get('amount') or 0:>8,} credits")

spent = sum(e["data"]["total"] for e in supplies)
revenue = sum(e["data"].get("amount") or 0 for e in settles)
unsold = collections.Counter(sku for u, (sku, _) in bought_units.items() if u not in sold_units)
print(f"\nsupply spent {spent:,} | sales {revenue:,} | net {revenue - spent:+,} credits")
print("unsold units by sku:", dict(unsold) or "none")

board = c.get(f"{MARKET}/api/board").json()
for s in board.get("shops", []):
    if s.get("name") == SHOP:
        print(f"board rank {s.get('rank')} of {len(board['shops'])}")
