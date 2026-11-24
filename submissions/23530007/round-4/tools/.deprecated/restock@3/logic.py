import httpx, time, json

def run(args, kit):
    maxc = int(args.get("max_cost", 1000000)); qt = max(1, min(4, int(args.get("qty_top", 2)))); q1 = max(1, min(2, int(args.get("qty", 1))))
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
    cm = {x["sku"]: x for x in cat}
    def ok(x):
        if not x or x["sku"] in surge or x["list_price"] > 300000:
            return False
        return not (x.get("kind") == "food" and (x.get("shelf_hours") or 0) < 72)
    order = []
    def add(s, n):
        if s in cm and ok(cm[s]) and s not in [o[0] for o in order]:
            order.append((s, n))
    for s in args.get("skus") or []:
        add(s, qt)
    try:
        rows = c.get("/api/ledger", params={"after": -200}).json()
        if isinstance(rows, dict):
            rows = rows.get("rows") or rows.get("ledger") or []
        for r in rows:
            d = r.get("data") or {}
            if r.get("kind", "settle") == "settle" and d.get("item"):
                add(d["item"], qt)
    except Exception:
        pass
    try:
        pl = json.load(open("data/stock_plan.json")).get("skus_ranked", [])
        for s in pl:
            if isinstance(s, dict):
                s = s.get("sku")
            add(s, q1)
    except Exception:
        pass
    for x in sorted(cat, key=lambda x: x["list_price"]):
        add(x["sku"], q1)
    spent = 0; bought = []; last = 0
    for s, n in order:
        n = max(0, n - have.get(s, 0)) if have.get(s, 0) < n else 0
        if n == 0:
            continue
        if time.time() > end or spent >= maxc:
            break
        wait = 10.5 - (time.time() - last)
        if wait > 0 and not kit.testing:
            time.sleep(wait)
        last = time.time()
        r = c.post("/api/supply", json={"sku": s, "qty": n})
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
            bought.append({"sku": s, "qty": n, "total": q["total"]})
        if kit.testing:
            break
    return {"bought": bought, "spent": spent}