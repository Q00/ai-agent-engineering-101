import time

import httpx

SKU = "G0746760c"
SHOP = "26512076"
TEXT = "상점 26512076에 동서 둥굴레차 50T 60g B등급 1개 있습니다. 2,750 credits이며, 채팅으로 “둥굴레차 하나 살게요”라고 보내주시면 결제서를 발급합니다."


def publish(market, headers, get, post):
    response = get(market + "/api/inventory", headers=headers, timeout=15)
    response.raise_for_status()
    units = response.json()["units"]
    now = int(time.time())
    available = any(
        row.get("sku") == SKU and row.get("grade") == "B"
        and row.get("status") not in {"sold", "settled", "expired"}
        and (row.get("expires_at") is None or row["expires_at"] > now)
        for row in units
    )
    if not available:
        return {"ok": False, "error": "둥굴레차 B등급 판매 가능 재고 없음"}

    url = market + "/api/forum"
    response = get(url, params={"role": "shop", "limit": 100}, timeout=15)
    response.raise_for_status()
    for item in response.json():
        if item.get("author") == SHOP and item.get("text") == TEXT:
            return {"ok": True, "post": item.get("id"), "already_posted": True}

    response = post(url, headers=headers, json={"text": TEXT}, timeout=15)
    if response.is_error:
        return {"ok": False, "http": response.status_code, "error": response.text[:500]}
    post_id = response.json().get("post")
    return {"ok": bool(post_id), "post": post_id, "already_posted": False}


def run(args, kit):
    if args.get("op") != "post" or kit.name != SHOP:
        return {"ok": False, "error": "invalid operation or shop"}
    if kit.testing:
        return {"ok": True, "post": 1, "simulated": True}
    try:
        return publish(kit.market.rstrip("/"), {"Authorization": "Bearer " + kit.token("shop")}, httpx.get, httpx.post)
    except httpx.TimeoutException:
        return {"ok": False, "error": "request timed out; check the forum for the post before trying again"}
    except (httpx.HTTPError, OSError, ValueError, KeyError) as error:
        return {"ok": False, "error": str(error)[:400]}
