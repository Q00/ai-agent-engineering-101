"""What the Round 4 agent actually does, from its own files (no model, no network except the ledger):
    python r4_metrics.py
customers (logs/talk.jsonl), tools (logs/forge.jsonl), moves (logs/react.jsonl), stock breadth (last inventory
observation), settled sales (public ledger entries naming my shop)."""
import collections, json, re, urllib.request
from pathlib import Path

def rows(p):
    try: return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]
    except OSError: return []

talk = rows("logs/talk.jsonl"); react = rows("logs/react.jsonl"); forge = rows("logs/forge.jsonl")
print(f"customers: {len(talk)} messages from {len({t.get('from') for t in talk})} people; replies with a checkout: "
      f"{sum(1 for t in talk if 'checkout' in str(t.get('reply','')) or '결제서' in str(t.get('reply','')))}")
ask = collections.Counter()
for t in talk:
    for w in ("계란","달걀","우유","두유","쌀","김치","나물","생수","휴지","라면","과자","커피","차","모니터","침대","매트리스","토퍼","소파","의자","세제"):
        if w in t.get("text", ""): ask[w] += 1
print("asked for:", ask.most_common(10))
print("moves:", collections.Counter(r.get("action") for r in react).most_common(8))
print("tools forged:", collections.Counter(f["tool"] for f in forge).most_common(), "| failed forges:", sum(1 for f in forge if not f.get("passed")))
inv = None
for r in reversed(react):
    if r.get("action") == "shop_market" and '"units"' in str(r.get("observation")):
        try: inv = json.loads(r["observation"])["result"]["body"]; break
        except Exception: continue
if inv:
    u = inv.get("units", [])
    print(f"stock: balance {inv.get('balance') or 0:,} | {len(u)} units, {len({x['sku'] for x in u})} SKUs:", collections.Counter(x["name"][:12] for x in u).most_common(8))
try:
    led = json.load(urllib.request.urlopen("https://market.ourolabs.ai/api/ledger?after=-500", timeout=15))
    mine = [e for e in led if e.get("kind") == "settle" and "yeonsong2" in json.dumps(e.get("data", {}))]
    print(f"settled sales naming my shop in the newest 500 ledger entries: {len(mine)}")
except Exception as e:
    print("ledger:", e)
