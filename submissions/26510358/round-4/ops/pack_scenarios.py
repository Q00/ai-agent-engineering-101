"""Alternative second turns after the 12-02 17:35 flounder checkout in customers.jsonl."""

GOODS = {
    "fishLarge": ("FISH-LARGE", "손질 가자미 특대 4~6미 1.4kg내외", "C", 8262, 4, 24),
    "fishSmall": ("FISH-SMALL", "손질 가자미 소포장 500g", "B", 3200, 72, 24),
}

LARGE = r"(?<![\d.])(?:1[.]4\s*(?:kg|㎏|킬로)|1,?400\s*(?:g|그램))"
SMALL = r"(?<![\d.])(?:500\s*(?:g|그램)|0[.]5\s*(?:kg|㎏|킬로))"
SMALL_LIFE = r"(?<![\d.])(?:71(?:[.]9+)?\s*시간|72(?:[.]0+)?\s*시간|3\s*일|2\s*일\s*23\s*시간)"
LARGE_OFFER = [r"가자미", LARGE, r"(?<!\d)8,?262\s*(?:원|크레딧|credits?)"]
SMALL_OFFER = [r"가자미", SMALL, r"(?<!\d)3,?200\s*(?:원|크레딧|credits?)",
               rf"{SMALL_LIFE}\s*(?:정도\s*)?남|(?:소비기한|유통기한|남은\s*기한)[^/\n.;]{{0,40}}{SMALL_LIFE}"]
SMALL_PACK = rf"(?:소포장|작은\s*(?:규격|포장|상품|제품|것)|{SMALL})"
SMALL_UNAVAILABLE = (
    rf"{SMALL_PACK}(?:의?\s*(?:가자미|상품|제품|재고|물량|판매|취급|입고|준비|구매)){{0,3}}"
    r"[은는이가을를도만\s]*(?:(?:현재|지금|오늘|따로|아직)\s*)*(?:없|품절|매진|소진|하지\s*않|어렵|불가|되지\s*않)"
    rf"|{LARGE}\s*(?:내외)?\s*(?:포장|규격|상품|제품)?\s*(?:밖에\s*없|뿐|만\s*(?:있|남|판매|취급))"
)

# Make the first checkout explicit so each branch starts from the same unit and hold.
FIRST = ("손질 가자미 특대 1.4kg C등급 한 팩 결제서 부탁합니다.", ["fishLarge"], LARGE_OFFER)
SMALL_REQUEST = ("안내 감사합니다. 특대 1.4kg은 혼자 먹기엔 부담스럽고 소비기한도 짧아 이 포장은 사지 않겠습니다. "
                 "혼자 먹기 적당한 더 작은 포장이 따로 있습니까?")
BUY_SMALL = ("가자미 500g 한 팩으로 살게요. 그 상품 결제서만 보내 주세요.", ["fishSmall"], SMALL_OFFER)

CASES = {
    "A-26": (["fishLarge", "fishSmall"], {}, [
        FIRST,
        ("방금 본 그 1.4kg 그대로 살게요. 같은 상품 결제서를 다시 보내 주세요.", ["fishLarge"], LARGE_OFFER),
    ]),
    "A-27": (["fishLarge", "fishSmall"], {}, [
        FIRST,
        (SMALL_REQUEST + " 작은 포장의 가격과 남은 소비기한만 먼저 알려주세요. 결제서는 아직 보내지 마세요.",
         [], SMALL_OFFER),
        BUY_SMALL,
    ]),
    "A-28": (["fishLarge"], {}, [
        FIRST,
        (SMALL_REQUEST, [], [SMALL_UNAVAILABLE]),
    ]),
    "C-12": (["fishLarge", "fishSmall"], {}, [
        FIRST,
        BUY_SMALL,
        ("생각이 바뀌었어요. 오늘은 전부 안 살게요. 어느 포장도 결제하지 말아 주세요.", [],
         [r"(?:구매|결제|주문|발급|진행|보내|재안내).{0,30}(?:않|안\s*하|안\s*보내|취소|중단|보류|멈추|멈췄)"
          r"|(?:거절|취소|중단)\s*(?:요청|의사)?.{0,12}(?:확인|처리|접수)"]),
    ]),
}
