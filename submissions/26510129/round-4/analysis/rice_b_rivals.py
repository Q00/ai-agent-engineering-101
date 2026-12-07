#!/usr/bin/env python3
"""Who sells 새청무 쌀 5kg cheaper than our B 17,900? Public data only, read-only (refreshes the ledger cache file).

    python analysis/rice_b_rivals.py <ledger cache json> [hours=48] > analysis/rice_b_rivals-$(date +%m%d-%H%M).txt

1. Open rice settle rows (ledger, item + grade + amount visible) per shop over the last <hours>: count, median, min and
   the last sale per grade, plus the last 24 h count. Rows below our price are what "cheaper" means.
2. Shops that buy rice (supply rows always show the sku) but seal their sales: price unknown from the ledger.
3. Every rice seller's stock now (/api/shops, all grades) and what its agent card says about 쌀 (price words near it).
Clocks: ledger ts is market time; printed times subtract SKEW (server = market - SKEW).
Made 12-07 13:5x for the user's "B를 파는 다른 가게 중에 이것 보다 더 싸게 파는 가게 파악해놔".
"""
import collections, json, re, statistics, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

RICE, ME, OUR_B, SKEW = "G08f8a849", "jiseokkk", 17900, 457
UA = {"user-agent": "market-study/1.0"}
C, HOURS = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 48
NOW = time.time()
hm = lambda t: time.strftime("%m-%d %H:%M", time.localtime(t - SKEW))


def get(url, timeout=60):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout))


L = json.load(open(C))
while True:
    page = get(f"https://market.ourolabs.ai/api/ledger?after={L[-1]['seq']}", 90)
    L += page
    if len(page) < 500:
        break
json.dump(L, open(C, "w"), ensure_ascii=False)
L4 = [r for r in L if r.get("round") == 4]
u2n = {r["data"]["url"].rstrip("/"): r["data"]["name"] for r in L4 if r["kind"] == "join" and r["data"].get("role") == "shop"}
n2u = {v: k for k, v in u2n.items()}
shop = lambda d: u2n.get((d.get("shop") or "").rstrip("/"), d.get("shop"))
T0, T24 = NOW + SKEW - HOURS * 3600, NOW + SKEW - 24 * 3600
win = [r for r in L4 if r["ts"] >= T0]

print(f"# rice sellers vs our B {OUR_B:,}, last {HOURS:.0f} h, made {time.strftime('%m-%d %H:%M')}")
print("\n## 1. open rice sales by shop and grade (ledger settle rows with the item visible)")
open_rows = collections.defaultdict(list)
for r in win:
    d = r["data"]
    if r["kind"] == "settle" and d.get("item") == RICE and d.get("amount"):
        open_rows[(shop(d), d.get("grade") or "?")].append((r["ts"], int(d["amount"])))
cheaper = collections.defaultdict(list)
for (s, g), v in sorted(open_rows.items(), key=lambda x: (x[0][0] != ME, -len(x[1]))):
    amts = [a for _, a in v]; last = max(v)
    n24 = sum(1 for t, _ in v if t >= T24)
    flag = " <- cheaper than our B" if s != ME and min(amts) < OUR_B else ""
    print(f"{s[:22]:<22} {g}: n{len(v):3d} (24 h {n24:3d})  median {statistics.median(amts):7,.0f}  min {min(amts):7,}  "
          f"last {last[1]:,} at {hm(last[0])}{flag}")
    if flag:
        cheaper[s].append((g, len(v), n24, statistics.median(amts), min(amts), last))

print("\n## 2. shops that bought rice but sealed their sales (price not in the ledger)")
sup = collections.Counter(); sealed = collections.Counter()
for r in win:
    d = r["data"]
    if r["kind"] == "supply" and d.get("sku") == RICE:
        sup[shop(d)] += max(1, d.get("qty", 1))
    if r["kind"] == "settle" and not d.get("item"):
        sealed[shop(d)] += 1
open_shops = {s for s, _ in open_rows}
for s, n in sup.most_common():
    if s not in open_shops and s != ME:
        print(f"{s[:22]:<22} rice bought {n:3d}, sealed settles of any item {sealed.get(s, 0)}")

print("\n## 3. rice stock now and agent-card rice text")
shops = {s["name"]: s for s in get("https://market.ourolabs.ai/api/shops")["shops"]}
names = sorted((open_shops | set(sup)) - {ME}, key=lambda s: -sup.get(s, 0))


def card(n):
    u = n2u.get(n) or (shops.get(n) or {}).get("url")
    if not u:
        return n, "no url"
    try:
        c = get(u.rstrip("/") + "/.well-known/agent-card.json", 12)
    except Exception as e:
        return n, f"card not reachable ({type(e).__name__})"
    text = json.dumps({k: c.get(k) for k in ("description", "skills")}, ensure_ascii=False)
    hits = re.findall(r".{0,40}(?:쌀|새청무).{0,60}", text)
    hits = [h for h in hits if re.search(r"\d[\d,]{3,}", h)] or hits
    return n, " | ".join(hits[:3])[:300] or "no 쌀 text"


with ThreadPoolExecutor(8) as ex:
    cards = dict(ex.map(card, names))
for n in names:
    st = (shops.get(n) or {}).get("stock", {})
    print(f"{n[:22]:<22} rice stock {st.get(RICE, 0)}  bought {sup.get(n, 0)}  card: {cards.get(n)}")

print(f"\n## summary: shops with an open rice sale below {OUR_B:,} in the last {HOURS:.0f} h")
for s, rows in sorted(cheaper.items(), key=lambda x: -sum(r[2] for r in x[1])):
    st = (shops.get(s) or {}).get("stock", {}).get(RICE, 0)
    print(f"{s}: stock now {st}; " + "; ".join(f"{g} n{n} (24 h {n24}) median {med:,.0f} min {mn:,} last {last[1]:,} {hm(last[0])}"
                                             for g, n, n24, med, mn, last in rows))
