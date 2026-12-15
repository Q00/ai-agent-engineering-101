import httpx, time, json
from datetime import datetime

DEF = [("G0467ce40",4),("G08f8a849",2),("Gab7c8b3d",2),("G0161459b",2),("G36ca7485",2),("G0260b9fc",1),("G02f9f99c",1),("Gee21123c",1),("G0622f5a0",1),("G7e33da25",1),("G7debc60c",1),("G1f5d00c7",1),("G3c4127d8",2),("G53c53244",1),("Gd0204ca5",1),("G5c96ee78",1),("G045659e8",1),("Ge30dbaab",2)]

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
    plan = [(p["sku"], int(p.get("qty", 1))) for p in args.get("plan") or []] or DEF
    cat = c.get("/api/catalog").json()
    if isinstance(cat, dict):
        cat = cat.get("items") or cat.get("catalog") or []
    cm = {x["sku"]: x for x in cat}
    spent = 0; bought = []; skipped = []; last = 0
    for s, n in plan:
        if time.time() > closes - 15 or spent >= maxs:
            break
        x = cm.get(s)
        if not x:
            skipped.append([s, "nocat"]); continue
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
        sh = shh * 3600
        for u in q.get("units", []):
            if x.get("kind") == "food":
                e = ts(u.get("expires_at"))
                if e is None:
                    continue
                left = e - time.time()
                if shh and shh <= 168:
                    if left <= sh / 2:
                        bad = "fresh"
                elif left < 5 * 86400:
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