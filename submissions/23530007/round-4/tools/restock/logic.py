import httpx, time, json, os
from datetime import datetime

DEF = [("G1f5bc355",3),("G42d033fd",2),("Gdd41552f",2),("G0622f5a0",2),("G7e33da25",2),("G02f9f99c",3),("Gf79a566a",1),("G82c2dc86",1),("G0d8316fb",1),("G02595b69",1),("G13e9d565",2),("G35745411",1),("G5a170ced",1),("G78043c87",1),("G08405dbb",1),("Gc678fb9b",1),("G6b5385ca",1),("Gd0204ca5",1),("G0467ce40",6),("G08f8a849",3),("Gab7c8b3d",3),("G0161459b",3),("G36ca7485",3)]

def ts(v):
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None

def run(args, kit):
    h = {"authorization": "Bearer " + kit.token("shop")}
    c = httpx.Client(base_url=kit.market, headers=h, timeout=15)
    w = c.get("/api/restock").json()
    if kit.testing:
        return {"test": True, "open": w.get("open")}
    if not w.get("open"):
        return {"open": False, "opens_at": w.get("opens_at")}
    closes = w.get("closes_at") or (time.time() + 170)
    maxs = int(args.get("max_spend", 3000000))
    plan = [(p["sku"], int(p.get("qty", 1))) for p in args.get("plan") or []]
    if not plan:
        try:
            plan = [(p["sku"], int(p.get("qty", 1))) for p in json.load(open("state/plan.json"))]
        except Exception:
            plan = []
    plan = plan or DEF
    inv = c.get("/api/inventory").json()
    have = {}
    for u in inv.get("units", []):
        have[u["sku"]] = have.get(u["sku"], 0) + 1
    bal = inv.get("balance") or 0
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
        x = cm.get(s)
        if not x:
            skipped.append([s, "nocat"]); continue
        if bal - spent < 1500000:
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
                    if left < 8: bad = "fresh"
                elif shh and shh <= 168:
                    if left < 24: bad = "fresh"
                elif left < 120:
                    bad = "short"
            elif u.get("grade") == "C":
                bad = "C"
        if bad or spent + q["total"] > maxs:
            skipped.append([s, bad or "cap"]); continue
        p = q["pay"]
        tx = kit.pay(p["to"], int(p["wei"]), p["data"], "shop")
        r2 = c.post("/api/supply", json={"quote": q["quote"], "tx_hash": tx})
        if r2.status_code == 200:
            spent += q["total"]; bought.append([s, n, q["total"]])
        else:
            skipped.append([s, "pay" + str(r2.status_code)])
    return {"bought": bought, "spent": spent, "skipped": skipped}