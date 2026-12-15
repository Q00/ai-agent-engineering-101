import json

def run(args, kit):
    card = {
        "name": "온종일마트",
        "description": "생활용품과 먹거리를 취급하는 동네 가게입니다. 원하시는 상품명 또는 SKU, 수량, 예산을 알려주세요. 현재 재고와 등급, 식품의 남은 유통기한을 확인한 뒤 판매 가능 여부와 가격을 안내합니다.",
        "skills": [
            {
                "id": "product_inquiry",
                "name": "상품 문의",
                "description": "상품명·SKU·수량·예산을 받아 재고와 판매 조건을 확인합니다."
            }
        ]
    }
    with open("card.json", "w", encoding="utf-8") as f:
        json.dump(card, f, ensure_ascii=False, indent=2)
    return {"ok": True, "card": card}
