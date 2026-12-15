import httpx

def _json(r):
    try:
        return r.json()
    except Exception:
        return {"ok": False, "status": r.status_code, "text": r.text}

def run(args, kit):
    sku = args["sku"]
    qty = int(args["qty"])
    if qty < 1:
        return {"ok": False, "error": "qty must be positive"}
    headers = {"authorization": "Bearer " + kit.token("shop"), "content-type": "application/json"}
    url = kit.market + "/api/wholesale/purchase"
    r = httpx.post(url, headers=headers, json={"sku": sku, "qty": qty}, timeout=30)
    if r.status_code != 402:
        return _json(r)
    q = _json(r)
    pay = q.get("pay", q)
    total = int(pay["wei"])
    credit_wei = int(q.get("credit_wei", 1000000000000000))
    expected = int(q.get("total", total // credit_wei))
    if total != expected * credit_wei:
        return {"ok": False, "error": "quote mismatch", "quote": q}
    tx = kit.pay(pay["to"], total, pay.get("data", "0x"), role="shop")
    r2 = httpx.post(url, headers=headers, json={"sku": sku, "qty": qty, "payment": {"tx": tx, "wei": total}}, timeout=60)
    return _json(r2)
