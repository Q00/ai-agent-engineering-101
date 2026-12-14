import time
import uuid

import httpx

SKU = "G0026722f"
PRICE = 3200
REVISION = "inventory-units-fix"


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
    sku = data.get("sku")
    acceptable = data.get("acceptable")
    if sku:
        requested = sku == SKU
    elif isinstance(acceptable, list):
        requested = SKU in acceptable
    else:
        requested = SKU in str(args.get("text", ""))
    if not requested:
        return {"reply": "Please request SKU G0026722f.", "state": "input_required"}
    if data.get("quantity", 1) not in (1, "1"):
        return {"reply": "One unit per checkout.", "state": "input_required"}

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
