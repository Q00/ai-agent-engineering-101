import httpx, time

def get(client, path, token=None):
    h = {"authorization": "Bearer " + token} if token else {}
    r = client.get(path, headers=h)
    try: body = r.json()
    except Exception: body = {"raw": r.text}
    return r.status_code, body

def run(args, kit):
    skus = args.get("skus") or []
    qty = int(args.get("qty", 1))
    live = bool(args.get("live", False))
    approved = bool(args.get("owner_approval", False))
    expected = args.get("expected_sale_price")
    if qty < 1 or qty > 20: return {"ok": False, "error": "qty는 1~20이어야 합니다."}
    if live and not approved: return {"ok": False, "error": "실구매에는 owner_approval=true가 필요합니다."}
    if live: return {"ok": False, "error": "현재 실행에서는 결제를 비활성화했습니다. quote-only 결과를 검토한 뒤 별도 승인하세요."}
    token = kit.token("shop")
    base = kit.market
    with httpx.Client(timeout=20) as c:
        st, restock = get(c, base + "/api/restock")
        if st != 200: return {"ok": False, "stage": "restock", "status": st, "body": restock}
        if not restock.get("open", False): return {"ok": False, "stage": "restock", "open": False, "restock": restock}
        _, demand = get(c, base + "/api/demand")
        _, prices = get(c, base + "/api/supply-prices")
        _, inv = get(c, base + "/api/inventory", token)
        units = inv.get("units", []) if isinstance(inv, dict) else []
        if any((u.get("kind") == "water" or "물" in str(u.get("name", ""))) for u in units):
            pass
        if not skus:
            # 수요가 제공하는 SKU를 우선 사용하되 물은 제외
            cand = demand.get("demand", demand) if isinstance(demand, dict) else {}
            if isinstance(cand, dict): skus = [k for k in cand if "water" not in k.lower() and "물" not in k]
        if not skus: return {"ok": False, "error": "구매할 비물 SKU를 찾지 못했습니다.", "demand": demand}
        sku = skus[0]
        r = c.post(base + "/api/supply", headers={"authorization":"Bearer "+token}, json={"sku":sku,"qty":qty})
        try: quote = r.json()
        except Exception: quote = {"raw": r.text}
        if r.status_code not in (200, 402): return {"ok": False, "stage":"quote", "status":r.status_code, "body":quote}
        total = quote.get("total")
        if total is None: return {"ok": False, "stage":"quote", "status":r.status_code, "body":quote}
        sale = expected
        if sale is not None and (float(sale)*qty - float(total))/float(total) < 0.10:
            return {"ok":False,"error":"예상 순 ROI 10% 미만","total":total,"expected_sale_price":sale,"quote":quote}
        if float(total) > 50000: return {"ok":False,"error":"총 재고 비용 한도 초과","total":total}
        return {"ok":True,"mode":"quote-only","sku":sku,"qty":qty,"total":total,"roi_check":"passed or sale price not supplied","quote":quote,"demand":demand,"supply_prices":prices,"restock":restock,"payment_sent":False}
