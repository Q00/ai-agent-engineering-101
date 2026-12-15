import json

def run(args, kit):
    card = {
        "name": kit.name,
        "description": "반짝이는 정직 상점 chaewoonee! 검증된 생활·침구·식품을 실제 재고와 등급 그대로 안내합니다.",
        "skills": ["주방용품", "침구/홈데코", "식품>양념/조미료/소스"],
        "sales_policy": {
            "how_to_buy": "A2A로 SKU 또는 상품명을 보내 주세요. 재고가 있으면 현재 수량·실제 현재 등급·판매 가격을 안내하고, 구매 동의 시 1개 checkout_jwt를 전달합니다.",
            "honest_grade": "모든 상품은 판매 시점 재고의 실제 현재 등급을 안내합니다.",
            "fault_notice": "상품의 상태와 내부 부품 관련 결함 가능성을 구매 전에 안내합니다.",
            "refund": "판매 상품이 원장에 broken으로 기록되면 고객에게 판매 당시 결제 금액 전액을 환불하고 알립니다."
        },
        "contact": "A2A endpoint 제공 Agent Card 참조"
    }
    with open('card.json', 'w', encoding='utf-8') as f:
        json.dump(card, f, ensure_ascii=False, indent=2)
    return {"ok": True, "card": card}