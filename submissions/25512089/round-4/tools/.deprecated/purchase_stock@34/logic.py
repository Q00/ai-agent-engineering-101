import httpx


def run(args, kit):
    if not isinstance(args, dict):
        return {"ok": False, "error": "args must be an object"}
    skus = args.get("skus")
    if isinstance(skus, str):
        skus = [skus]
    if not isinstance(skus, list) or not skus or any(not isinstance(s, str) or not s.strip() for s in skus):
        return {"ok": False, "error": "skus must be a non-empty string array"}
    if len(set(skus)) != len(skus):
        return {"ok": False, "error": "duplicate SKU"}
    rawq = args.get("qty", 1)
    if isinstance(rawq, bool):
        return {"ok": False, "error": "invalid quantity"}
    if isinstance(rawq, int) and rawq > 0:
        quantities = {s: rawq for s in skus}
    elif isinstance(rawq, dict):
        quantities = rawq
    else:
        return {"ok": False, "error": "qty must be a positive integer or SKU map"}
    if set(quantities) != set(skus) or any(isinstance(quantities[s], bool) or not isinstance(quantities[s], int) or quantities[s] <= 0 for s in skus):
        return {"ok": False, "error": "invalid quantity"}
    live = args.get("live", False) is True
    if not live:
        if kit.testing:
            return {"ok": True, "mode": "quote", "skus": skus, "qty": quantities}
    else:
        if args.get("owner_authorization") is not True:
            return {"ok": False, "error": "explicit owner_authorization required"}
        if isinstance(args.get("max_total"), bool) or not isinstance(args.get("max_total"), (int, float)) or args["max_total"] < 0:
            return {"ok": False, "error": "valid max_total required"}
        if kit.testing:
            return {"ok": True, "mode": "validated", "skus": skus, "qty": quantities}
    url = kit.market.rstrip('/') + '/api/supply'
    headers = {"authorization": "Bearer " + kit.token("shop"), "content-type": "application/json"}
    try:
        r = httpx.post(url, json={"skus": skus, "qty": quantities}, headers=headers, timeout=60)
        try: body = r.json()
        except Exception: body = {"raw": r.text}
    except Exception as e:
        return {"ok": False, "error": "supply request failed", "detail": str(e)}
    result = {"ok": r.status_code in (200, 201, 402), "status": r.status_code, "response": body, "live": False}
    if not live:
        return result
    if not isinstance(body, dict):
        return {**result, "ok": False, "error": "invalid quote response"}
    total = body.get("total_cost", body.get("total"))
    if isinstance(total, bool) or not isinstance(total, (int, float)) or total > args["max_total"]:
        return {**result, "ok": False, "error": "quote total missing or exceeds max_total"}
    prices = args.get("expected_sale_price")
    if isinstance(prices, (int, float)) and not isinstance(prices, bool):
        expected = sum(prices * quantities[s] for s in skus)
    elif isinstance(prices, dict) and set(prices) >= set(skus) and all(isinstance(prices[s], (int, float)) and not isinstance(prices[s], bool) for s in skus):
        expected = sum(prices[s] * quantities[s] for s in skus)
    else:
        return {**result, "ok": False, "error": "expected_sale_price required for every SKU"}
    fee = body.get("fees", body.get("fee", 0))
    if isinstance(fee, bool) or not isinstance(fee, (int, float)) or expected < (total + fee) * 1.10:
        return {**result, "ok": False, "error": "insufficient projected margin"}
    to = body.get("pay_to", body.get("recipient"))
    wei = body.get("amount_wei", body.get("payment_wei"))
    if not isinstance(to, str) or not to or isinstance(wei, bool) or not isinstance(wei, int) or wei <= 0:
        return {**result, "ok": False, "error": "missing payment fields"}
    tx = kit.pay(to, wei, body.get("data", "0x"), role="shop")
    return {**result, "ok": True, "live": True, "payment": tx}
