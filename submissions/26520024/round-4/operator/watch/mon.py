import json, time, sys, statistics, subprocess, urllib.request
from collections import Counter
W = "/nas/home/uichan/ai-agent-engineering-101/submissions/26520024/week-12/"
sys.path.insert(0, W + "gateway")
K = 9 * 3600; OFF = 409
lt = lambda t: time.strftime("%H:%M", time.gmtime(float(t) - OFF + K))
g = lambda u: json.load(urllib.request.urlopen(u, timeout=30))
print("==", time.strftime("%m-%d %H:%M:%S"))
ps = subprocess.run("ps -eo pid,lstart,args | grep '[g]ateway\\|[a]gent_kit.py' | grep python | cut -c1-48", shell=True, capture_output=True, text=True).stdout
print("processes:", ps.strip().replace("\n", " || ") or "NONE RUNNING")
print("restarts:", " | ".join(open(W + "round-4/logs/restarts.log").read().splitlines()[-2:]))
try:
    o = g("http://127.0.0.1:8790/books")["ours"]; print("books:", {k: o[k] for k in ("bought", "sold", "revenue", "sold_2h", "expired", "stock", "net")})
    u = g("http://127.0.0.1:8790/usage"); print("usage:", u["usd"], "of", u["budget_usd"], u.get("mode"))
except Exception as e:
    print("GATEWAY NOT ANSWERING:", e)
L = [json.loads(l) for l in open(W + "round-4/logs/subagents.jsonl") if l.strip()]
now = max(x.get("ts", 0) for x in L); h = now - 3600
a = [x for x in L if x.get("purpose") == "customer_answer" and x["ts"] > h]
s = sorted(x["seconds"] for x in a) or [0]
print(f"answers 1h: {len(a)} median {s[len(s)//2]} max {s[-1]} over60 {sum(v>60 for v in s)} checkout {sum(1 for x in a if x.get('checkout'))}")
print("errors 1h:", Counter((x.get("role"), x.get("purpose"), x.get("error")) for x in L if x.get("ts", 0) > h and x.get("ok") is False).most_common(6))
c = Counter()
for x in L:
    if x.get("ts", 0) > h and (x.get("usd") or x.get("cost_usd")): c[x.get("role")] += x.get("usd") or x.get("cost_usd")
print("cost 1h:", {k: round(v, 2) for k, v in c.most_common()})
print("refill:", [(lt(x["ts"] + OFF), x.get("notes"), x.get("wrote"), x.get("error")) for x in L if x.get("purpose") == "refill_pilot"][-3:])
T = [json.loads(l) for l in open(W + "round-4/logs/talk.jsonl") if l.strip()]
tc = Counter(time.strftime("%H", time.gmtime(float(x["ts"]) - OFF + K)) for x in T if float(x["ts"]) > float(T[-1]["ts"]) - 5 * 3600)
print("talks by hour:", sorted(tc.items()))
ask = Counter()
for x in T:
    if float(x["ts"]) > float(T[-1]["ts"]) - 3600:
        for w in ("계란", "쌀", "김치", "두부", "우유", "화장지", "휴지", "생수", "라면", "콩나물", "과일", "세제", "요거트", "치킨", "견과", "취나물", "현미", "국수", "커피"):
            if w in x["text"]: ask[w] += 1
print("asked 1h:", ask.most_common(10))
d = json.load(open(W + "state/books.json")); U, S, E = d["units"], d["sold"], d["expired"]
mnow = max(x[0] for x in d["settles"])
rec = [(u, x) for u, x in S.items() if x["ts"] > mnow - 3600]
print("sales 1h:", len(rec), "profit", sum(x["amount"] - x["fee"] - U[u]["cost"] for u, x in rec))
cat = {r["sku"]: r for r in g("https://market.ourolabs.ai/api/catalog")}
for u, x in sorted(S.items(), key=lambda z: -z[1]["ts"])[:6]:
    print("  ", lt(x["ts"]), cat[U[u]["sku"]]["name"][:20], x["grade"], x["amount"], "profit", x["amount"] - x["fee"] - U[u]["cost"])
import books as B
b = B.Books("https://market.ourolabs.ai", d["shop"], W + "state/books.json", clock=lambda: mnow); b.catalog = cat
held = Counter(v["sku"] for u, v in U.items() if u not in S and u not in E)
st = json.load(open(W + "state/brief.json"))
print("refill list:", st.get("refill"))
for t in st.get("refill") or []:
    cr = b.crowding(t["sku"]); print("  ", cat[t["sku"]]["name"][:18], "have", held.get(t["sku"], 0), "keep", t["keep"], {k: cr[k] for k in ("supply", "sales", "price", "before", "ok")})
# market trend: top sellers 4h with est. profit, not crowded
rows = []
for sku in {x[1] for x in b.settles if x[0] > mnow - 4 * 3600}:
    lp = (cat.get(sku) or {}).get("list_price") or 0
    if lp < 5000: continue
    cr = b.crowding(sku)
    if cr["sales"] < 3: continue
    p = cr["price"]; prof = int(p - p // 100 - 210 - lp * 0.51)
    rows.append((prof * min(cr["sales"], 6), prof, cr["sales"], cr["supply"], cr["ok"], cat[sku].get("shelf_hours"), cat[sku]["name"][:22], sku))
rows.sort(reverse=True)
print("market 4h (score, est profit, sales, supply, not crowded, shelf h, name, sku):")
for r in rows[:7]: print("  ", r)
R = [json.loads(l) for l in open(W + "round-4/logs/react.jsonl") if l.strip()][-400:]
for x in [x for x in R if x.get("action") == "forum_post" and '"posted": true' in str(x.get("observation"))][-1:]:
    ob = str(x.get("observation")); i = ob.find('"text"'); t = ob[i + 9:ob.find('", "post_id"')]; print("post", len(t), ":", t)
fails = [x for x in R if x.get("action") == "forum_post" and '"posted": true' not in str(x.get("observation")) and not (x.get("args") or {}).get("dry_run")]
print("forum_post not posted (recent):", len(fails), str(fails[-1].get("observation"))[:160] if fails else "")
print("queue:", [(q["name"], q.get("sent"), q.get("attempts"), str(q.get("last_error"))[:100]) for q in st["overseer"]["queue"]])
print("tool versions:", {k: v["version"] for k, v in st["overseer"].get("versions", {}).items() if k in ("a2a_handler", "forum_post", "price_book_set", "stock_buy")})
print("brief refill:", st["brief"].get("refill"), "| buying:", str(st["brief"].get("buying"))[:260])
soon = Counter()
try:
    inv = [x for x in R if x.get("action") == "inventory_full"][-1]
except IndexError:
    inv = None
bp = [p for p in g("https://market.ourolabs.ai/api/forum?limit=100&role=buyer") if "Daintlab" in p["text"]]
print("household posts about us (of newest 100):", len(bp))
for p in bp[-4:]: print("   B:", p["text"][:200].replace("\n", " "))
log = open(W + "round-4/logs/agent-kit.log").read().splitlines()
print("busy lines:", sum("busy" in l for l in log), "| last log:", log[-1][:140])
