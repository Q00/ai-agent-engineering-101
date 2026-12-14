import time
import httpx
REVISION = "storefront-product-inquiries-v2"
PRODUCTS = {
    "G0026722f": ("무타공 클립형 키친타월 걸이", 3200, ("키친타월걸이", "키친타올걸이", "행주홀더", "papertowelholder")),
    "G0746760c": ("동서 둥굴레차 50T 60g", 2750, ("둥굴레차", "둥글레차", "dunggulletea", "solomonsealtea")),
    "Gcab5371f": ("이케아 이스타드 지퍼백", 3740, ("이스타드", "지퍼백", "이케아지퍼백", "istad")),
}
def run(args, kit):
    if args.get("op") == "revision":
        return {"revision": REVISION}
    text = str(args.get("text") or "")
    data = args.get("data") if isinstance(args.get("data"), dict) else {}
    sku = data.get("sku")
    low = text.casefold()
    if not sku:
        for code, (_, _, aliases) in PRODUCTS.items():
            if code.casefold() in low or any(alias.casefold() in low for alias in aliases):
                sku = code
                break
    try:
        response = httpx.get(kit.market.rstrip("/") + "/api/inventory", headers={"Authorization": "Bearer " + kit.token("shop")}, timeout=15)
        response.raise_for_status()
        rows = response.json().get("units", [])
    except Exception:
        return {"reply": "현재 재고 조회가 지연되고 있습니다. 잠시 뒤 다시 문의해 주세요.", "state": "input_required"}
    now = int(time.time())
    available = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        expiry = row.get("expires_at")
        if row.get("sku") in PRODUCTS and row.get("unit") and row.get("status") not in ("sold", "settled", "expired") and row.get("grade") != "expired" and (expiry is None or expiry > now):
            available.setdefault(row["sku"], row)
    if not sku:
        items = ", ".join(f"{PRODUCTS[c][0]} ({c}) {PRODUCTS[c][1]:,} credits" for c in available)
        return {"reply": "판매 중: " + items + ". 구매할 상품을 알려주세요.", "state": "input_required"}
    if sku not in available:
        return {"reply": "요청한 상품은 현재 재고가 없습니다.", "state": "input_required"}
    name, price, _ = PRODUCTS[sku]
    row = available[sku]
    buying = any(word in low for word in ("살게", "구매", "주문", "결제", "buy", "checkout"))
    if not buying:
        return {"reply": f"{name}은 현재 재고가 있고 1개 {price:,} credits입니다. 인증 재고 등급은 {row.get('grade') or '미기재'}, 유통기한은 {row.get('expires_at') or '미기재'}입니다.", "state": "input_required"}
    payload = {"id": "checkout-" + str(int(time.time() * 1000000)), "shop": kit.name, "shop_url": kit.shop_url, "item": sku, "price": price, "task": args.get("task_id") or "checkout", "currency": "credits", "iat": now, "unit": row["unit"]}
    try:
        token = kit.sign_jwt(payload, "shop")
    except Exception:
        return {"reply": "결제서 발급이 지연되고 있습니다.", "state": "input_required"}
    return {"reply": f"{name} 1개 {price:,} credits의 checkout을 발급했습니다.", "data": {"checkout_jwt": token}, "state": "completed"}
