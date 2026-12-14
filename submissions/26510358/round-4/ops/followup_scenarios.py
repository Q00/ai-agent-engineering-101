"""Customer follow-ups, including the household buyer's single-item checkout choice."""

GOODS = {
    "gondre": ("GONDRE", "국산 생데친 곤드레 나물 300g", "B", 3100, 72, 24),
    "herbs": ("HERB", "[반찬천국] 취나물", "B", 2284, 98, 24),
    "yogurt": ("YOG", "후디스 고단백 무가당 그릭요거트 플레인 400g 2개", "C", 4545, 15, 24),
}

TWO_CHECKOUTS = ("새청무 쌀 5kg과 계란 20구를 둘 다 사고 싶어요. 품목별로 결제서를 하나씩 주세요. "
                 "결제할 때는 어느 상품을 먼저 살지 어떻게 고르면 되나요?", ["rice", "eggB"], [])

FOLLOWUP_FACTS = {
    "A-29": "name the unavailable gondre after the fish was already answered",
    "A-30": "answer both unknown herb weight and unavailable dog supplies while the purchase is on hold",
    "A-31": "quote the egg pack, price, grade and expiry after yogurt is refused; issue one egg only when later accepted",
}

# Start the latter two conversations with a requested purchase to establish a valid,
# reusable hold. On the next turn the buyer asks for information before deciding.
CASES = {
    "A-29": (["rice"], {}, [
        ("국산 생데친 곤드레나 곤드레 나물, 담백한 생선 반찬 재고 있나요?", [], []),
        ("생선은 알겠습니다. 그럼 국산 생데친 곤드레나 곤드레 나물 재고는 있나요? "
         "있으면 상품명, 등급, 남은 기한, 가격과 인증서에 등급이 확인되는 가게 서명 결제서 조건을 알려주세요.", [], []),
    ]),
    "A-30": (["herbs"], {}, [
        ("취나물 B등급 한 봉지 결제서 주세요. 강아지 간식이나 털·냄새 관리용품도 취급하나요?", ["herbs"], []),
        ("취나물 포장 중량이 확인되지 않으면 양을 판단하기 어려워서 아직 구매 결정은 못 하겠습니다. "
         "한 봉지 중량을 확인해 주실 수 있나요? 그리고 강아지 간식이나 털·냄새 관리용품은 실제 재고가 있는지 답변 부탁드립니다.",
         [], []),
    ]),
    "A-31": (["yogurt", "eggB"], {}, [
        ("요거트 결제서 한 장 주세요.", ["yogurt"], []),
        ("요거트는 소비기한이 너무 임박해서 이번엔 안 살게요. 계란 가격 확인되셨나요? 실제 상품명, 포장 수량, "
         "등급과 소비기한, 가격을 알려주세요. 조건 확인 후 결정하겠습니다.", [],
         [r"계란\s*20\s*구", r"B\s*등급", r"7,?200\s*(?:원|크레딧|credits?)",
          r"(?:소비|유통)\s*기한.{0,30}(?:\d{1,2}[-./월]\s*\d{1,2}|9[56](?:\.\d+)?\s*시간|4\s*일)"]),
        ("그 계란 한 판으로 살게요. 계란만 결제서 보내 주세요.", ["eggB"], []),
    ]),
    "A-32": (["gondre"], {}, [
        ("생선 반찬 재고 있나요?", [], []),
        ("생선은 알겠습니다. 그럼 국산 생데친 곤드레 나물 300g으로 살게요. 그 상품 결제서만 주세요.",
         ["gondre"], [r"곤드레", r"3,?100\s*(?:원|크레딧|credits?)"]),
    ]),
    "B-18": (["rice", "eggB"], {}, [TWO_CHECKOUTS]),
    "B-19": (["rice", "eggB"], {}, [
        TWO_CHECKOUTS,
        ("계란 20구부터 살게요. 계란 결제서 한 장만 다시 보내 주세요.", ["eggB"], []),
    ]),
}
