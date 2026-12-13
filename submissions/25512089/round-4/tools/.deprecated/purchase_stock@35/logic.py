import httpx


def run(args, kit):
    if not isinstance(args, dict):
        return {"ok": False, "error": "args must be object"}
    skus = args.get("skus")
    qty = args.get("qty", 1)
    live = args.get("live", False)
    if not isinstance(skus, list) or not skus or any(not isinstance(x, str) or not x for x in skus):
        return {"ok": False, "error": "skus must be non-empty string list"}
    if isinstance(qty, bool) or not isinstance(qty, (int, dict)):
        return {"ok": False, "error": "qty must be integer or object"}
    if isinstance(qty, int) and (qty < 1 or qty > 20):
        return {"ok": False, "error": "qty out of range"}
    if isinstance(qty, dict):
        for s in skus:
            q = qty.get(s)
            if isinstance(q, bool) or not isinstance(q, int) or q < 1 or q > 20:
                return {"ok": False, "error": "invalid quantity for " + s}
    if not isinstance(live, bool):
        return {"ok": False, "error": "live must be boolean"}
    if live and args.get("owner_authorization") is not True:
        return {"ok": False, "error": "owner authorization required"}
    if live and (not isinstance(args.get("max_total"), (int, float)) or isinstance(args.get("max_total"), bool) or args["max_total"] <= 0):
        return {"ok": False, "error": "positive max_total required"}
    if live and args.get("expected_sale_price") is None:
        return {"ok": False, "error": "expected sale price required"}
    base = kit.market
    headers = {"authorization": "Bearer " + kit.token("shop"), "content-type": "application/json"}
    results = []
    pairs = [(s, qty if isinstance(qty, int) else qty[s]) for s in skus]
    for sku, q in pairs:
        r = httpx.post(base + "/api/supply", headers=headers, json={"sku": sku, "qty": q}, timeout=kit.testing and 10 or 60)
        try: body = r.json()
        except Exception: body = {"raw": r.text}
        item = {"sku": sku, "qty": q, "status": r.status_code, "response": body}
        if r.status_code not in (200, 402):
            results.append(item)
            continue
        if not live:
            results.append(item)
            continue
        total = body.get("total")
        pay = body.get("pay")
        if not isinstance(total, (int, float)) or isinstance(total, bool) or not isinstance(pay, dict):
            return {"ok": False, "error": "invalid quote/payment fields", "results": results, "quote": item}
        if total > args["max_total"]:
            return {"ok": False, "error": "quote exceeds max_total", "total": total, "results": results}
        exp = args["expected_sale_price"]
        sale = exp.get(sku) if isinstance(exp, dict) else exp
        if not isinstance(sale, (int, float)) or isinstance(sale, bool) or sale < total * 1.10:
            return {"ok": False, "error": "insufficient expected margin", "total": total, "expected_sale_price": sale, "results": results}
        try:
            tx = kit.pay(pay["to"], int(pay["wei"]), pay["data"], role="shop")
        except Exception as e:
            return {"ok": False, "error": "payment failed", "detail": str(e), "results": results}
        if not isinstance(tx, str) or not tx:
            return {"ok": False, "error": "missing tx hash", "results": results}
        rr = httpx.post(base + "/api/supply", headers=headers, json={"quote": body.get("quote"), "tx_hash": tx}, timeout=kit.testing and 10 or 60)
        try: rb = rr.json()
        except Exception: rb = {"raw": rr.text}
        results.append({"sku": sku, "qty": q, "quote_status": r.status_code, "confirm_status": rr.status_code, "response": rb})
    return {"ok": True, "live": live, "results": results}
