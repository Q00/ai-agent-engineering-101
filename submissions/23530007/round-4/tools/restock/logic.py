import httpx, time, json, os
from datetime import datetime

DEF = [("G1f5bc355",1),("G42d033fd",1),("Gdd41552f",1),("G0622f5a0",1),("G7e33da25",1),("G0467ce40",3)]

def P(path, d):
    try:
        v = json.load(open('ops/params.json', encoding='utf-8'))
        for k in path.split('.'):
            v = v[k]
        return v if isinstance(v, type(d)) or (isinstance(d, float) and isinstance(v, int)) else d
    except Exception:
        return d

def ts(v):
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None

def log(kit, row):
    if kit.testing:
        return
    try:
        with open("state/buys.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except Exception:
        pass

def run(args, kit):
    h = {"authorization": "Bearer " + kit.token("shop")}
    c = httpx.Client(base_url=kit.market, headers=h, timeout=15)
    w = c.get("/api/restock").json()
    if kit.testing:
        return {"test": True, "open": w.get("open")}
    if not w.get("open"):
        oa = w.get("opens_at") or 0
        d = oa - time.time()
        if 0 <= d <= 65:
            time.sleep(d + 1)
            for _ in range(8):
                w = c.get("/api/restock").json()
                if w.get("open"):
                    break
                time.sleep(1.5)
        if not w.get("open"):
            return {"open": False, "opens_at": w.get("opens_at")}
    closes = w.get("closes_at") or (time.time() + 170)
    maxs = int(args.get("max_spend", 3000000))
    reserve = int(P('stock.wallet_reserve', 1500000))
    ceil = int(P('stock.ceiling', 1500000))
    m48 = float(P('quote.fresh48_min_hours', 8)); m168 = float(P('quote.fresh168_min_hours', 24))
    mlong = float(P('quote.long_min_days', 5)) * 24
    skipg = P('quote.skip_goods_grade', ['C'])
    plan = [(p["sku"], int(p.get("qty", 1))) for p in args.get("plan") or []]
    if not plan:
        try:
            plan = [(p["sku"], int(p.get("qty", 1))) for p in json.load(open("state/plan.json"))]
        except Exception:
            plan = []
    plan = plan or DEF
    try:
        cap = int(json.load(open("state/cap.json")).get("target", 200000))
    except Exception:
        cap = 200000
    cap = max(200000, min(cap, ceil))
    inv = c.get("/api/inventory").json()
    have = {}
    scost = 0
    for u in inv.get("units", []):
        have[u["sku"]] = have.get(u["sku"], 0) + 1
        scost += int(u.get("cost") or 0)
    bal = inv.get("balance") or 0
    if scost >= cap:
        return {"bought": [], "spent": 0, "skipped": [["all", "target"]], "stock_cost": scost, "target": cap}
    cat = c.get("/api/catalog").json()
    if isinstance(cat, dict):
        cat = cat.get("items") or cat.get("catalog") or []
    cm = {x["sku"]: x for x in cat}
    spent = 0; bought = []; skipped = []; last = 0
    for s, n in plan:
        n = n - have.get(s, 0)
        if n <= 0:
            continue
        if time.time() > closes - 15 or spent >= maxs:
            break
        if scost + spent >= cap:
            skipped.append([s, "target"]); break
        x = cm.get(s)
        if not x:
            skipped.append([s, "nocat"]); continue
        if bal - spent < reserve:
            skipped.append([s, "reserve"]); break
        wait = 10.5 - (time.time() - last)
        if wait > 0:
            time.sleep(wait)
        last = time.time()
        r = c.post("/api/supply", json={"sku": s, "qty": n})
        if r.status_code != 402:
            skipped.append([s, r.status_code]); continue
        q = r.json()
        bad = None
        shh = x.get("shelf_hours") or 0
        for u in q.get("units", []):
            if x.get("kind") == "food":
                e = ts(u.get("expires_at"))
                if e is None:
                    continue
                left = (e - time.time()) / 3600
                if shh and shh <= 48:
                    if left < m48: bad = "fresh"
                elif shh and shh <= 168:
                    if left < m168: bad = "fresh"
                elif left < mlong:
                    bad = "short"
            elif u.get("grade") in skipg:
                bad = "C"
        if bad or spent + q["total"] > maxs or scost + spent + q["total"] > cap or bal - spent - q["total"] < reserve:
            skipped.append([s, bad or "cap"]); log(kit, {"t": int(time.time()), "sku": s, "qty": n, "total": q.get("total"), "skip": bad or "cap"}); continue
        p = q["pay"]
        tx = kit.pay(p["to"], int(p["wei"]), p["data"], "shop")
        r2 = c.post("/api/supply", json={"quote": q["quote"], "tx_hash": tx})
        if r2.status_code == 200:
            spent += q["total"]; bought.append([s, n, q["total"]])
            log(kit, {"t": int(time.time()), "sku": s, "qty": n, "total": q["total"], "took": True})
        else:
            skipped.append([s, "pay" + str(r2.status_code)])
    return {"bought": bought, "spent": spent, "skipped": skipped, "stock_cost": scost, "target": cap}