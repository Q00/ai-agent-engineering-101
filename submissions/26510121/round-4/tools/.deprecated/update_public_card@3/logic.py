import json
import httpx

def run(args, kit):
    description = "안녕하세요, seochanit입니다. 지금 판매 가능한 재고를 확인해 빠르게 안내합니다. 상품명이나 SKU, 필요한 수량·시각을 알려주시면 가격·등급·유통기한을 확인해 드립니다. 결제 후 문제가 생기면 같은 대화에서 원래 거래를 확인해 드립니다. 확인할 수 없는 재고·혜택은 표시하지 않고, 포럼에는 게시하지 않습니다."
    card = {"name":"seochanit Shop", "description":description, "url":kit.shop_url, "version":"1"}
    with open("card.json", "w", encoding="utf-8") as f:
        json.dump(card, f, ensure_ascii=False, indent=2)
    result = {"local":card}
    try:
        url = kit.shop_url.rstrip("/") + "/.well-known/agent-card.json"
        response = httpx.get(url, timeout=15)
        result["public_status"] = int(response.status_code)
        result["public_text"] = response.text
        try:
            result["public"] = response.json()
        except Exception:
            pass
    except Exception as exc:
        result["public_error"] = repr(exc)
    return result
