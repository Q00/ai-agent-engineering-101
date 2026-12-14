import re
import time
import uuid

import httpx

SKU = "G0026722f"
PRICE = 3200
REVISION = "storefront-text-orders"
PRODUCT = "무타공 클립형 키친타월 걸이"
PRODUCT_TERMS = ("키친타월걸이", "키친타올걸이", "행주홀더", "주방수건걸이", "papertowelholder")
PURCHASE_TERMS = (
    "사고싶", "살게", "사겠습니다", "구매", "주문", "결제", "주세요", "주실",
    "wanttobuy", "wouldliketobuy", "iwantone", "illtake",
)
DECLINE_TERMS = ("사지않", "사고싶지않", "안살", "구매안", "구매하지않", "주문하지않", "don'twanttobuy")


def available_units(inventory):
    rows = inventory.get("units") if isinstance(inventory, dict) else None
    if not isinstance(rows, list):
        raise ValueError("Inventory response has no units array")
    return [
        row for row in rows
        if isinstance(row, dict)
        and row.get("sku") == SKU
        and isinstance(row.get("unit"), str)
        and row["unit"]
        and row.get("grade") != "expired"
        and row.get("status") not in ("sold", "settled", "expired")
    ]


def run(args, kit):
    if args.get("op") == "revision":
        return {"revision": REVISION}

    data = args.get("data")
    if not isinstance(data, dict):
        data = {}
    text = str(args.get("text") or "")
    compact = "".join(text.casefold().split())
    sku = data.get("sku")
    acceptable = data.get("acceptable")
    if sku:
        requested = sku == SKU
    elif isinstance(acceptable, list):
        requested = SKU in acceptable
    else:
        requested = SKU.casefold() in compact or (
            any(term in compact for term in PRODUCT_TERMS)
            and any(term in compact for term in PURCHASE_TERMS)
            and not any(term in compact for term in DECLINE_TERMS)
        )
    if not requested:
        return {
            "reply": f"판매 품목은 {PRODUCT}({SKU})이며 1개 {PRICE:,} credits입니다. 주문하시면 재고를 확인하고 checkout을 발급합니다.",
            "state": "input_required",
        }
    text_quantity = re.search(r"(?<![a-zA-Z0-9])(\d+)\s*(?:개|units?\b)", text, re.IGNORECASE)
    quantity = data.get("quantity", text_quantity.group(1) if text_quantity else 1)
    if quantity not in (1, "1"):
        return {"reply": "checkout은 한 번에 1개만 발급합니다.", "state": "input_required"}

    if kit.testing:
        inventory = args["mock_inventory"]
    else:
        response = httpx.get(
            kit.market.rstrip("/") + "/api/inventory",
            headers={"Authorization": "Bearer " + kit.token("shop")},
            timeout=15,
        )
        response.raise_for_status()
        inventory = response.json()

    units = available_units(inventory)
    if len(units) != 1:
        return {
            "reply": f"{REVISION}: found {len(units)} available units for {SKU}",
            "state": "input_required",
        }
    row = units[0]
    checkout_id = "checkout-" + uuid.uuid4().hex
    payload = {
        "id": checkout_id,
        "shop": kit.name,
        "shop_url": kit.shop_url,
        "item": SKU,
        "price": PRICE,
        "task": args.get("task_id") or checkout_id,
        "currency": "credits",
        "iat": int(time.time()),
        "unit": row["unit"],
    }
    for field in ("cert", "claim", "warranty_hours", "private"):
        if row.get(field) is not None:
            payload[field] = row[field]
    return {
        "reply": f"{REVISION}: checkout issued for {PRICE} credits",
        "data": {"checkout_jwt": kit.sign_jwt(payload, "shop")},
        "state": "completed",
    }
