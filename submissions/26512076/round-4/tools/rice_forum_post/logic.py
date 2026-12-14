import time
import httpx

SKU = "G08f8a849"
SHOP = "26512076"
TEXT = "🍚 새청무 5kg, 딱 한 포 준비했습니다\n독도사랑 새청무 쌀 5kg · G08f8a849 · 1개 · 12,500 credits\n문의하시면 인증 재고의 등급과 소비기한을 먼저 확인해 드리고, 조건이 맞으면 결제서를 바로 발급합니다.\n찾으시는 분은 G08f8a849 1개로 말씀해 주세요."

def run(args, kit):
    if args.get("op") != "post" or str(kit.name) != SHOP:
        return {"ok": False, "error": "invalid operation or shop"}
    if kit.testing:
        return {"ok": True, "post": 1, "simulated": True}
    base = kit.market.rstrip("/")
    headers = {"Authorization": "Bearer " + kit.token("shop")}
    try:
        r = httpx.get(base + "/api/inventory", headers=headers, timeout=15)
        r.raise_for_status()
        now = int(time.time())
        units = r.json().get("units", [])
        available = [u for u in units if isinstance(u, dict) and u.get("sku") == SKU and u.get("unit") and u.get("status") not in {"sold", "settled", "expired"} and u.get("grade") != "expired" and (u.get("expires_at") is None or u.get("expires_at") > now)]
        if not available:
            return {"ok": False, "error": "G08f8a849 인증 재고 1개가 판매 가능하지 않습니다."}
        r = httpx.get(base + "/api/forum", params={"role": "shop", "limit": 100}, headers=headers, timeout=15)
        r.raise_for_status()
        for item in r.json():
            if item.get("author") == SHOP and item.get("text") == TEXT:
                return {"ok": True, "post": item.get("id"), "already_posted": True, "grade": available[0].get("grade"), "expires_at": available[0].get("expires_at")}
        r = httpx.post(base + "/api/forum", headers=headers, json={"text": TEXT}, timeout=15)
        r.raise_for_status()
        post_id = r.json().get("post")
        return {"ok": bool(post_id), "post": post_id, "already_posted": False, "grade": available[0].get("grade"), "expires_at": available[0].get("expires_at")}
    except (httpx.HTTPError, OSError, ValueError, KeyError) as e:
        return {"ok": False, "error": str(e)[:400]}
