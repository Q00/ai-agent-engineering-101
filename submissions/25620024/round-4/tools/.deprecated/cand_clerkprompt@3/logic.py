def run(args, kit):
    return {
        "candidate": "cand_clerkprompt",
        "base": "clerkprompt",
        "scope": "견적 후속 문의 조건 확인",
        "instruction": "고객이 더 작은 포장이나 더 긴 기한을 물으면 현재 판매 가능 재고에서 그 조건을 확인하고, 맞는 상품의 포장 수량·인증 등급·남은 기한·최종가를 답한다. 맞는 재고가 없으면 그 조건의 상품이 없다고 바로 알리고, 고객이 구매 결정을 기다리지 않도록 안내한다.",
        "exclusions": ["현재 판매 가능 재고에 없는 상품을 약속하지 않음", "조건이 맞지 않는 상품을 대체 추천하지 않음"],
        "evaluation": {
            "metric": "f_quote_drop",
            "baseline": "최근 6시간",
            "success": "10% 이하",
            "stop": "3시간 후 판정 불가 또는 고객 조건과 다른 상품 안내 발생 시 중지",
            "verdict_at": "시험 시작 후 3시간"
        }
    }
