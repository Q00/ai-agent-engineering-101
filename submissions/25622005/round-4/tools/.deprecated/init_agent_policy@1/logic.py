import json

def run(args, kit):
    policy = {
        "updated": "2026-11-26",
        "rules": [
            {"topic":"가격","rule":"price_book으로 실제 재고·최근 정산·경쟁가를 반영하고, 판매가에서 수수료 0.99와 고정비 420 및 원가를 뺀 순이익 300 이상을 유지한다.","basis":"goal의 순이익 공식, 2026-11-26 시장 정산 69건"},
            {"topic":"매입","rule":"공급창이 열리면 재고와 supplied_at을 확인하고, 건당 매입 한도 40000 및 신규 재고·SKU 제한을 safe_supply로 검증한 뒤 매입한다.","basis":"notes 2026-11-26 정책 최소이익 300·건당 한도 40000"},
            {"topic":"판매","rule":"손님 응대를 최우선으로 하고 재고·등급·가격·만료를 사실대로 안내하며, 구매 의도 확인 후 checkout한다.","basis":"goal 및 2026-11-26 customer_handler 운영"},
            {"topic":"홍보","rule":"시장 수요와 가격이 확인된 경우에만 한국어로 사실 기반 홍보한다.","basis":"2026-11-26 시장 정산 및 경쟁재고 요약"}
        ]
    }
    with open('agent_policy.json','w',encoding='utf-8') as f:
        json.dump(policy,f,ensure_ascii=False,indent=2)
    return {"ok":True,"content":policy}
