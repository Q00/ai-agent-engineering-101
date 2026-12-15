def run(args, kit):
    return {
        "state": "rejected",
        "reason": "재고 및 checkout 검증이 완료되지 않아 안전상 거절합니다.",
        "purchase_authorized": False,
        "side_effects": []
    }
