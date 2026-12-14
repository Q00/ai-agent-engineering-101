import re
import time
import uuid

import httpx

REVISION = "storefront-two-products"
PRODUCTS = {
    "G0026722f": ("무타공 클립형 키친타월 걸이", 3200, ("키친타월걸이", "키친타올걸이", "행주홀더", "papertowelholder")),
    "G0746760c": ("동서 둥굴레차 50T 60g", 2750, ("둥굴레차", "둥글레차", "dunggulletea", "solomonsealtea")),
}
BUY_WORDS = ("사고싶", "살게", "사겠습니다", "구매", "주문", "결제", "주세요", "wanttobuy", "wouldliketobuy", "illtake")
DECLINE = ("사지않", "사고싶지않", "안살", "구매안", "구매하지않", "주문하지않", "don'twanttobuy")


def run(args, kit):
    if args.get("op") == "revision":
        return {"revision": REVISION}

    data = args.get("data") if isinstance(args.get("data"), dict) else {}
    text = str(args.get("text") or "")
    compact = "".join(text.casefold().split())
    sku = data.get("sku")
    acceptable = data.get("acceptable")
    if isinstance(sku, str) and sku:
        requested = [sku] if sku in PRODUCTS else []
    elif isinstance(acceptable, list):
        requested = [code for code in PRODUCTS if code in acceptable]
    else:
        buying = any(word in compact for word in BUY_WORDS) and not any(word in compact for word in DECLINE)
        requested = [
            code for code, (_, _, aliases) in PRODUCTS.items()
            if code.casefold() in compact or (buying and any(alias in compact for alias in aliases))
        ]

    count = re.search(r"(?<![a-zA-Z0-9])(\d+)\s*(?:개|units?\b)", text, re.IGNORECASE)
    if data.get("quantity", count.group(1) if count else 1) not in (1, "1"):
        return {"reply": "checkout은 한 번에 1개만 발급합니다.", "state": "input_required"}

    if kit.testing:
        inventory = args["mock_inventory"]
    else:
        response = httpx.get(kit.market.rstrip("/") + "/api/inventory",
                             headers={"Authorization": "Bearer " + kit.token("shop")}, timeout=15)
        response.raise_for_status()
        inventory = response.json()
    rows = inventory.get("units") if isinstance(inventory, dict) else None
    if not isinstance(rows, list):
        raise ValueError("Inventory response has no units array")

    now = int(time.time())
    available = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        code, unit_id = row.get("sku"), row.get("unit")
        expiry = row.get("expires_at")
        if (not isinstance(code, str) or code not in PRODUCTS or not isinstance(unit_id, str) or not unit_id
                or row.get("grade") == "expired" or row.get("status") in ("sold", "settled", "expired")
                or (isinstance(expiry, (int, float)) and expiry <= now)):
            continue
        available.setdefault(code, row)

    offers = [
        f"{PRODUCTS[code][0]} ({code}) {PRODUCTS[code][1]:,} credits"
        for code in available
    ]
    if not requested:
        reply = "판매 중: " + ", ".join(offers) + ". 구매할 상품 하나를 알려주세요." if offers else "현재 판매 가능한 재고가 없습니다."
        return {"reply": reply, "state": "input_required"}
    code = next((code for code in requested if code in available), None)
    if code is None:
        return {"reply": "요청한 상품은 현재 재고가 없습니다.", "state": "input_required"}

    row = available[code]
    name, price, _ = PRODUCTS[code]
    checkout_id = "checkout-" + uuid.uuid4().hex
    payload = {"id": checkout_id, "shop": kit.name, "shop_url": kit.shop_url, "item": code,
               "price": price, "task": args.get("task_id") or checkout_id, "currency": "credits", "iat": now, "unit": row["unit"]}
    for field in ("cert", "claim", "warranty_hours", "private"):
        if row.get(field) is not None:
            payload[field] = row[field]
    return {"reply": f"{name} 1개 {price:,} credits의 checkout을 발급했습니다.",
            "data": {"checkout_jwt": kit.sign_jwt(payload, "shop")}, "state": "completed"}
