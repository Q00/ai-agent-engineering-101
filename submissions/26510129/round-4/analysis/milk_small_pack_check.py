#!/usr/bin/env python3
"""Did the milk name (owner message 75) and the per-pack line (shop_handler v27, message 76) change who pays? Read-only
(refreshes the ledger cache file).

    python analysis/milk_small_pack_check.py <ledger cache json> > analysis/milk_small_pack_check-$(date +%m%d-%H%M).txt

Before = the 48 h up to 12-07 16:22 (v26, old name); after = 12-07 16:22 -> now.
A milk customer = a talk.jsonl row whose reply carries a checkout for 흰우유 (old or new name) or 소화가잘되는우유.
"Small" = the customer's text matches v27's own small-pack pattern (after its "X 말고" blanking), so both periods are
split the same way; after the change the reply should then carry the line "낱개로는 팔지 않습니다" (counted).
Paid = a ledger settle at our shop by that customer within 20 min of the checkout (ledger market time = server + 457 s).
Also: units sold a day (sales.jsonl, lags), what customers wrote after getting the line, and words that would mean
the two prices confused them.
Baseline (this script, 48 h before): 흰우유 small-pack askers 8/38 paid (21%), other askers 39/51 (76%).
Revert rules set 12-07 16:3x: small askers paying under 12% with 15 or more of them, or other askers under 60% with 15
or more, or milk units a day down more than 20% against before, or 3 or more customers disputing the amount -> name
back by owner message (plan only) and ask the user about re-forging v26. Success = small askers at 30% or more.
"""
import collections, json, re, sys, time, urllib.request

ME, SKEW, LSK = "jiseokkk", 395, 457
WHITE, LACTO = "Ge0830546", "G0011e806"
C = sys.argv[1]
T = time.mktime(time.strptime("2026-12-07 16:22", "%Y-%m-%d %H:%M"))
NOW = time.time()
UA = {"user-agent": "market-study/1.0"}
hm = lambda t: time.strftime("%m-%d %H:%M", time.localtime(t))
SMALL = re.compile("낱개|소량|소포장|소용량|작은|한 ?팩|1~2팩|한두|혼자|너무 많|많아서|많으면")
Q = re.compile(r"첨부한 결제서: (흰우유[^\n]*?|소화가잘되는우유[^\n]*?) ([ABC])등급 ([\d,]+)크레딧")
LINE = "낱개로는 팔지 않습니다"


def blank(text):          # the first substitution of shop_handler answer()
    return re.sub(r"([가-힣A-Za-z0-9]+) *(?:말고|아니고|아니라|빼고)", lambda m: " " * len(m.group()), text)


L = json.load(open(C))
while True:
    page = json.load(urllib.request.urlopen(urllib.request.Request(
        f"https://market.ourolabs.ai/api/ledger?after={L[-1]['seq']}", headers=UA), timeout=90))
    L += page
    if len(page) < 500:
        break
json.dump(L, open(C, "w"), ensure_ascii=False)
L4 = [r for r in L if r.get("round") == 4 and r["ts"] - LSK >= T - 49 * 3600]
mine = {r["data"]["url"].rstrip("/") for r in L if r.get("round") == 4 and r["kind"] == "join" and r["data"].get("name") == ME}
orders = {r["data"]["order"]: r["data"].get("buyer") for r in L4 if r["kind"] == "order"}
paid = collections.defaultdict(list)
for r in L4:
    d = r["data"]
    if r["kind"] == "settle" and (d.get("shop") or "").rstrip("/") in mine:
        paid[d.get("buyer") or orders.get(d.get("order"))].append(r["ts"] - LSK)
edge = L[-1]["ts"] - LSK - 1200

talk = [json.loads(l) for l in open("logs/talk.jsonl", encoding="utf-8") if l.strip()]
talk = [t for t in talk if T - 48 * 3600 <= t["ts"] < edge and "owner-test" not in str(t.get("from"))]
bycust = collections.defaultdict(list)
for t in talk:
    bycust[t["from"]].append(t)

print(f"# milk small-pack check, made {time.strftime('%m-%d %H:%M')}; change at {hm(T)}; ledger usable to {hm(edge)}")
for name, a, b in (("before (48 h, v26, old name)", T - 48 * 3600, T), ("after (v27, new name)", T, NOW)):
    seen = {}
    for t in talk:
        if not (a <= t["ts"] < b):
            continue
        m = Q.search(t.get("reply") or "")
        if not m:
            continue
        k = (t["from"], int(t["ts"] // 3600))
        if k not in seen:
            seen[k] = (t, "white" if m.group(1).startswith("흰우유") else "lacto")
    h = (min(b, edge) - a) / 3600
    print(f"\n## {name}: {h:.1f} h, {len(seen)} milk checkouts to distinct customers ({len(seen) / max(h, .1) * 24:.1f}/day)")
    for prod in ("white", "lacto"):
        for small in (True, False):
            rows = [t for (t, p) in seen.values() if p == prod and bool(SMALL.search(blank(t.get("text", "")))) == small]
            n = len(rows)
            p = sum(1 for t in rows if any(t["ts"] - 60 <= x <= t["ts"] + 1200 for x in paid.get(t["from"], [])))
            ln = sum(1 for t in rows if LINE in (t.get("reply") or ""))
            print(f"  {prod:<5} {'small-pack askers' if small else 'other askers     '}: quoted {n:3d} paid {p:3d} ({(p / n if n else 0):4.0%}); replies with the new line {ln}")
    if a >= T:
        got = [t for (t, _) in seen.values() if LINE in (t.get("reply") or "")]
        print("  what customers wrote after getting the line (next message within 20 min):")
        dispute = 0
        for t in got[-12:]:
            nxt = [x.get("text", "") for x in bycust[t["from"]] if t["ts"] < x["ts"] <= t["ts"] + 1200]
            pay = any(t["ts"] - 60 <= x <= t["ts"] + 1200 for x in paid.get(t["from"], []))
            print(f"    {hm(t['ts'])} {'PAID  ' if pay else 'unpaid'} {t['from'][:10]}: " + (nxt[0][:120].replace("\n", " ") if nxt else "(no further message)"))
        for t in got:
            for x in bycust[t["from"]]:
                if t["ts"] < x["ts"] <= t["ts"] + 1200 and re.search(r"금액이 다|가격이 다|454|554|642|746|1개당.*(결제|맞)", x.get("text", "")):
                    dispute += 1
        print(f"  customers whose next message mentions the per-pack figure or a different amount: {dispute}")

sales = [json.loads(l) for l in open("logs/sales.jsonl") if l.strip()]
last = max(s["ts"] - SKEW for s in sales)
print(f"\n## units sold (sales.jsonl to {hm(last)})")
for name, a, b in (("before 48 h", T - 48 * 3600, T), ("after", T, last)):
    h = max((b - a) / 3600, .1)
    for sku, nm in ((WHITE, "흰우유"), (LACTO, "소화우유")):
        rows = [s for s in sales if s["sku"] == sku and a <= s["ts"] - SKEW < b]
        left = sum(s["price"] - (s.get("unit_cost") or 0) - (s.get("shop_fee") or 0) for s in rows)
        print(f"  {name:<12} {nm}: {len(rows):3d} sold = {len(rows) / h * 24:5.1f}/day, left {left / h * 24:8,.0f}/day")
