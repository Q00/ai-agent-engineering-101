import httpx


def run(args, kit):
    if not isinstance(args, dict):
        return {"ok": False, "error": "args must be an object"}
    skus = args.get("skus")
    if isinstance(skus, str):
        skus = [skus]
    if not isinstance(skus, list) or not skus or any(not isinstance(x, str) or not x for x in skus):
        return {"ok": False, "error": "skus must be a non-empty string array"}
    if len(set(skus)) != len(skus):
        return {"ok": False, "error": "duplicate SKU"}
    q = args.get("qty", 1)
    if isinstance(q, dict):
        quantities = q
    elif isinstance(q, int) and q > 0:
        quantities = {s: q for s in skus}
    else:
        return {"ok": False, "error": "qty must be a positive integer or SKU map"}
    if any(s not in quantities or not isinstance(quantities[s], int) or quantities[s] <= 0 for s in skus):
        return {"ok": False, "error": "invalid quantity"}
    live = args.get("live", False) is True
    if live and args.get("owner_authorization") is not True:
        return {"ok": False, "error": "explicit owner_authorization required"}
    if live and not isinstance(args.get("max_total"), (int, float)):
        return {"ok": False, "error": "max_total required for live purchase"}
    if kit.testing:
        return {"ok": True, "mode": "quote" if not live else "validated", "skus": skus, "qty": quantities}
    url = kit.market.rstrip('/') + '/api/supply'
    payload = {"skus": skus, "qty": quantities}
    headers = {"authorization": "Bearer " + kit.token("shop"), "content-type": "application/json"}
    r = httpx.post(url, json=payload, headers=headers, timeout=kit.timeout if hasattr(kit, 'timeout') else 60)
    try: body = r.json()
    except Exception: body = {"raw": r.text}
    result = {"ok": r.status_code in (200, 201, 402), "status": r.status_code, "response": body, "live": False}
    if r.status_code == 402 or not live:
        return result
    total = body.get("total_cost", body.get("total")) if isinstance(body, dict) else None
    if not isinstance(total, (int, float)) or total > args["max_total"]:
        return {**result, "ok": False, "error": "quote total missing or exceeds max_total"}
    prices = args.get("expected_sale_price")
    if isinstance(prices, (int, float)): expected = sum(prices * quantities[s] for s in skus)
    elif isinstance(prices, dict): expected = sum(float(prices[s]) * quantities[s] for s in skus if s in prices)
    else: return {**result, "ok": False, "error": "expected_sale_price required"}
    fee = float(body.get("fees", body.get("fee", 0))) if isinstance(body, dict) else 0
    if expected < (total + fee) * 1.10:
        return {**result, "ok": False, "error": "insufficient projected margin"}
    pay_to = body.get("pay_to") or body.get("recipient")
    wei = body.get("amount_wei") or body.get("payment_wei")
    if not pay_to or not isinstance(wei, int):
        return {**result, "ok": False, "error": "missing payment fields"}
    tx = kit.pay(pay_to, wei, body.get("data", "0x"), role="shop")
    return {**result, "ok": True, "live": True, "payment": tx, "response": body}
