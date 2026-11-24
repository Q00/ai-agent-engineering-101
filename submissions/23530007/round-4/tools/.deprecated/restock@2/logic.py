import httpx, time

def run(args, kit):
    maxc = int(args.get("max_cost", 1000000)); qty = max(1, min(2, int(args.get("qty", 1))))
    h = {"authorization": "Bearer " + kit.token("shop")}
    c = httpx.Client(base_url=kit.market, headers=h, timeout=20)
    w = c.get("/api/restock").json()
    if not w.get("open") and not kit.testing:
        return {"open": False, "opens_at": w.get("opens_at"), "closes_at": w.get("closes_at")}
    end = time.time() + 160
    inv = c.get("/api/inventory").json()
    surge = {s["sku"] for s in inv.get("surge", [])}
    have = {}
    for u in inv.get("units", []):
        have[u["sku"]] = have.get(u["sku"], 0) + 1
    cat = c.get("/api/catalog").json()
    if isinstance(cat, dict):
        cat = cat.get("items") or cat.get("catalog") or []
    el = []
    for x in cat:
        if x["sku"] in surge or x["list_price"] > 300000 or have.get(x["sku"], 0) >= 2:
            continue
        if x.get("kind") == "food" and (x.get("shelf_hours") or 0) < 72:
            continue
        el.append(x)
    el.sort(key=lambda x: x["list_price"])
    spent = 0; bought = []
    last = 0
    for x in el:
        if time.time() > end or spent >= maxc:
            break
        wait = 10.5 - (time.time() - last)
        if wait > 0 and not kit.testing:
            time.sleep(wait)
        last = time.time()
        r = c.post("/api/supply", json={"sku": x["sku"], "qty": qty})
        if r.status_code != 402:
            if r.status_code == 429:
                break
            continue
        q = r.json()
        if spent + q["total"] > maxc:
            continue
        p = q["pay"]
        tx = kit.pay(p["to"], int(p["wei"]), p["data"], "shop")
        r2 = c.post("/api/supply", json={"quote": q["quote"], "tx_hash": tx})
        if r2.status_code == 200:
            spent += r2.json().get("total", q["total"])
            bought.append({"sku": x["sku"], "qty": qty, "total": q["total"]})
        if kit.testing:
            break
    return {"bought": bought, "spent": spent}