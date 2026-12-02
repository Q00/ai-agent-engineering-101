"""Real multi-turn conversations of 12/2, replayed turn by turn through the sale path with the live features on.

Customers ask in several turns. Each case below failed in production (a decline answered with a checkout, a question
about the checkout's grade answered with the same checkout, a weight question answered with "no matching stock", a
"말고" that blocked the whole message, fruit answered with kimchi). The expectations are what a good shop says.
"""
import json
import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
from base64 import urlsafe_b64encode
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from shop import live
from shop import negotiation_bridge as nb
from shop.negotiation_bridge import local_stock_a2a
from shop.store import Store

NOW = 100


def token(claims):
    return "h." + urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=") + ".s"


SHELF = [
    ("G159be1f8", "[반찬천국] 취나물", "C", 3950, 1418),
    ("G08f8a849", "독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종", "B", 20900, 7000),
    ("Gab7c8b3d", "한계란 난각번호 1번 계란 무항생제 유정란 20구", "B", 12900, 5500),
    ("G35745411", "국내산 시금치 1kg", "B", 10900, 5000),
    ("G53c53244", "1.맛있는 두유 GT 담백한맛 190ml x 24개", "A", 9900, 4500),
    ("G36ca7485", "제철과일 사과 가정용 2kg (14-16과)", "B", 8500, 3800),
    ("Gee21123c", "[호랑이김치] 국산100% 전라도 배추 포기김치 김장", "C", 19000, 6000),
    ("G42d033fd", "국내산 부추 1kg/ 아삭한 식감 신선한 향긋함", "C", 9000, 3500),
    ("G0746760c", "동서 둥굴레차 50T 60g", "C", 4580, 1500),
    ("Gca5eec8c", "신발 bb화 하이탑운동화 농구화 면신발 패션운동", "A", 48000, 20000),
    ("G3c4127d8", "2026년 햅쌀 국산 백미 쌀 2kg 소포장 상등급", "B", 7700, 3000),
    ("G7debc60c", "천연암반수로 키운 꼬불이 콩나물 1kg", "B", 4900, 2000),
    ("G5c96ee78", "정식수입 사토노유키 실큰두부 300g 1팩 상온보관 멸균두부", "C", 5000, 1800),
    ("G4896d826", "이클립스 스피어민트향 34g x 2개 금연사탕 입냄세제거", "B", 6690, 2500),
    ("Ge7c7a1f6", "크리넥스 3겹 데코&소프트 와이드 35mX24롤", "A", 26500, 9000),
    ("Gd0204ca5", "[농협] 안동생명콩 국산콩 연두부 300g×5팩", "B", 10900, 4000),
]


class ReplayTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "replay.sqlite")
        self.store.initialize()
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(nb, "prepare_store", return_value=self.store))
        for name, value in {"market_price": lambda sku, grade: None, "customer": lambda name: {},
                            "shop_price": lambda sku, shop: None, "concerns": lambda: {},
                            "sku_demand": lambda: {}, "cover_days": lambda: 1.2, "preorders": lambda now=None: {},
                            "remember_preorder": lambda sku, now: None, "record_decision": lambda row: None,
                            "own_sold": lambda: {}}.items():
            self.stack.enter_context(patch.object(live, name, side_effect=value))
        self.stack.enter_context(patch.object(nb, "_catalog_sku_for", return_value=None))
        self.stack.enter_context(patch.object(nb, "_category_of_sku", return_value="식품>김치/반찬/즉석요리"))
        units = [{"unit": f"u-{sku}", "sku": sku, "name": name, "grade": grade, "cost": cost, "list_price": price,
                  "expires_at": NOW + 3 * 86400} for sku, name, grade, price, cost in SHELF]
        self.options = {"inventory": {"round": 4, "units": units},
                        "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                        "observed_at": NOW, "now": NOW, "shop": "seochanit", "shop_url": "https://shop.example"}
        self.sign = Mock(side_effect=token)

    def talk(self, task, *texts):
        history, replies = [], []
        for text in texts:
            out = local_stock_a2a(dict(self.options, args={"task_id": task, "history": list(history), "text": text,
                                                           "claimed_from": "손님"}), self.sign)
            self.assertFalse(out.get("defer"), (text, out))
            replies.append(out)
            history += [{"them": text}, {"you": out.get("reply"), "data": out.get("data")}]
        return replies

    @staticmethod
    def jwt(out):
        return (out.get("data") or {}).get("checkout_jwt")

    def test_a_decline_is_honoured_and_the_unit_released(self):          # 형다희 07:15
        first, second = self.talk("decline",
            "SKU G159be1f8 상품의 지금 실제 재고, 등급, 소비기한과 총가격을 알려주세요. 조건이 맞으면 서명된 결제서도 부탁드립니다.",
            "안내 감사합니다. C등급이고 인증서에서 등급을 확인할 수 없어 제 기준에 맞지 않으니 이번 취나물은 구매하지 않을게요.")
        self.assertTrue(self.jwt(first))
        self.assertIsNone(self.jwt(second))
        self.assertIn("구매하지 않으셔도 됩니다", second["reply"])
        self.assertIsNone(self.store.stock_checkout_for_task("4", "decline"))

    def test_a_question_about_the_checkouts_grade_is_answered(self):    # 김진혁 09:16
        first, second = self.talk("grade",
            "가족이 먹을 쌀 5kg 찾습니다. 독도사랑 새청무 쌀 재고가 지금도 있나요? 등급과 소비기한, 가격을 알려주세요. 조건 맞으면 살게요.",
            "감사합니다. 보내주신 결제서에도 실제 등급이 B로 표시되어 있나요? 결제서에 등급이 표시되지 않는다면 이번엔 보류하겠습니다.")
        self.assertTrue(self.jwt(first))
        self.assertIn("결제서에 등급 B", second["reply"])
        self.assertNotIn("거둬들였", second["reply"])
        self.assertTrue(self.store.stock_checkout_for_task("4", "grade"))          # still held for them

    def test_attribute_questions_get_facts_not_no_match(self):           # 석주영 09:49
        first, second = self.talk("attr",
            "[반찬천국] 취나물 G159be1f8 재고 문의드려요. 포장 중량, 등급과 소비기한, 최종 가격을 알려주세요. 조건 확인 전에는 발급하지 말아 주세요.",
            "감사합니다. 다만 포장 중량과 생나물인지 건나물인지가 아직 확인되지 않았네요. 그 두 가지를 확인해 주실 수 있나요? 조건이 확인되기 전에는 구매하지 않을게요.")
        self.assertIsNone(self.jwt(first))
        self.assertIn("중량", second["reply"])
        self.assertIn("생·건조", second["reply"])
        self.assertNotIn("일치하는 상품을 현재 재고에서 확인하지 못했습니다", second["reply"])
        self.assertIsNone(self.jwt(second))

    def test_decline_plus_a_new_request(self):                           # 안영생 22:51
        first, second = self.talk("eggs",
            "계란 있나요? 포장량·등급·소비기한·가격 알려주세요. 조건 맞으면 결제서 부탁합니다.",
            "20구는 너무 많아서 계란은 안 사겠습니다. 소량 우유나 며칠 먹을 정도의 소량 채소 재고가 있는지, 포장량·등급·기한·가격 알려주세요. 조건 맞으면 결제서 부탁합니다.")
        self.assertTrue(self.jwt(first))
        self.assertIn("구매하지 않으셔도 됩니다", second["reply"])
        self.assertIn("시금치", second["reply"])
        egg = json.loads(nb.urlsafe_b64decode(self.jwt(first).split(".")[1] + "==")) if self.jwt(first) else {}
        self.assertNotEqual((json.loads(nb.urlsafe_b64decode(self.jwt(second).split(".")[1] + "=="))
                             if self.jwt(second) else {}).get("item"), egg.get("item"))

    def test_malgo_sets_aside_only_its_word(self):                       # 허규수 10:35
        first, = self.talk("soy",
            "혼자 마실 두유 작은 묶음을 찾소. 상품명과 수량, 등급, 소비기한, 최종 가격을 알려 주시오. 24개 대용량 말고 작은 묶음이 있으면 좋겠소. 조건 확인 전 결제서는 내지 마시오.")
        self.assertIn("두유", first["reply"])
        self.assertIsNone(self.jwt(first))

    def test_fruit_is_not_answered_with_kimchi(self):                    # 안월희 22:54
        first, = self.talk("fruit",
            "집에서 먹을 제철 과일이랑 주말에 나눠 먹을 단팥빵이나 소금빵을 찾는데요. 지금 실제 재고 있는 상품의 양, 가격, 등급, 소비기한을 알려주세요.")
        self.assertIn("사과", first["reply"])
        self.assertNotIn("포기김치", first["reply"])
        self.assertNotIn("부추", first["reply"])

    def test_buy_with_a_question_gets_the_answer_and_the_checkout(self): # 김기영 22:38
        first, second = self.talk("tea",
            "동서 둥굴레차 50T 60g 지금도 살 수 있나요? 남은 기한이랑 결제서 금액도 확인 부탁해요. 김밥이나 떡볶이는 완제품 재고 있으면 그것도 알려주세요.",
            "동서 둥굴레차 50T 60g C등급으로 살게요. 남은 소비기한을 알려주시고 유효한 결제서 발행해 주세요.")
        self.assertTrue(self.jwt(first))
        self.assertIn("떡볶이", first["reply"])
        self.assertEqual(self.jwt(second), self.jwt(first))
        self.assertIn("소비기한", second["reply"])

    def test_a_category_then_a_pick_with_questions(self):                # 강원영 12:54
        first, second = self.talk("veg",
            "대가족 찌개랑 반찬에 쓸 신선 채소 찾는데요, 부추나 시금치 같은 품목이면 실제 재고, 등급, 가격, 남은 기한 좀 알려주세요.",
            "국내산 부추 1kg으로 볼게요. 정확한 소비기한이 언제까지인지, 지금 어떻게 보관 중인지 알려주세요. 확인하고 살지 결정하겠습니다.")
        self.assertIn("부추", second["reply"])
        self.assertIn("소비기한", second["reply"])

    def test_checkout_hold_with_an_expiry_question_and_an_unknown_item(self):   # 고의중 (셔틀콕)
        first, second = self.talk("shuttle",
            "계란 재고를 봤는데 한계란 무항생제 유정란 20구 B등급이 6,839원 맞나요? 남은 소비기한을 알려 주세요. 결제서는 내지 마시오.",
            "결제서는 아직 보류할게요. 소비기한이 현재 기준으로 정확히 몇 시간 남았는지 확인해 주세요. 그리고 배드민턴 셔틀콕은 재고가 있나요?")
        self.assertIn("시간 남았습니다", second["reply"])
        self.assertIn("셔틀콕은 지금 저희 가게에 재고가 없습니다", second["reply"])
        self.assertNotIn("구매하지 않으셔도", second["reply"])          # a hold on the checkout is not a decline

    def test_received_then_a_new_product(self):                           # 오영훈 (세제)
        first, second = self.talk("soap",
            "맛있는 두유 GT 담백한맛 190ml 24개 오늘도 실제 재고 있나요? 소비기한과 최종 가격 알려주세요. 조건 맞으면 결제서 부탁합니다.",
            "두유는 잘 받았습니다. 세탁세제나 섬유유연제는 오늘 실제 판매 가능한 재고가 있나요? 대체품은 필요 없습니다.")
        self.assertIn("세제", second["reply"])
        self.assertNotIn("두유", second["reply"])
        self.assertNotIn("구매하지 않으셔도", second["reply"])          # "대체품은 필요 없습니다" is not a decline

    def test_a_question_about_the_held_item_and_a_second_product(self):  # 이난임 (쌀 + 둥굴레차)
        first, second = self.talk("rice-tea",
            "집에서 먹을 쌀 5kg 있으면 등급, 소비기한, 가격 알려주시고 조건 맞으면 결제서도 부탁드립니다.",
            "쌀 결제서 인증서 등급이 B등급으로 확인되는지 먼저 알려 주세요. 그리고 동서 둥굴레차 50T도 실제 재고가 있으면 등급, 소비기한, 가격을 알려 주세요.")
        self.assertIn("결제서에 등급 B", second["reply"])
        self.assertIn("둥굴레차", second["reply"])

    def test_switching_to_another_product_does_not_answer_about_the_held_one(self):   # 강원영 / 양유린
        first, second = self.talk("switch",
            "국내산 시금치 1kg 있나요? 등급, 가격, 남은 기한 알려주세요. 괜찮으면 결제서 부탁합니다.",
            "국내산 부추 1kg으로 볼게요. 정확한 소비기한이 언제까지인지, 지금 어떻게 보관 중인지 알려주세요. 확인하고 살지 결정하겠습니다.")
        self.assertIn("부추", second["reply"])
        self.assertIn("보관 방법", second["reply"])
        self.assertNotIn("시금치", second["reply"])
        self.assertIsNone(self.jwt(second))                            # "확인하고 살지 결정": a hold

    def test_size_pack_price_and_unknown_products(self):                # 강주석 / 최규숙 / 이희월 / 이예슬
        _, shoes = self.talk("shoes", "농구화 bb화 하이탑운동화 있나요? 가격 알려주세요. 결제서 부탁합니다.",
                             "아직 구매 결정은 안 했습니다. 가능한 사이즈와 등급부터 알려주세요.")
        self.assertIn("사이즈", shoes["reply"])
        _, eggs = self.talk("pack", "계란 있나요? 결제서 주세요.", "지금 있는 계란 중 10~15구 소량 팩이 실제로 있는지 알려주세요.")
        self.assertIn("더 작은 묶음은 지금 없습니다", eggs["reply"])
        _, spinach = self.talk("price", "국내산 시금치 1kg 있나요? 결제서 주세요.",
                               "포럼엔 5,984원이라고 올라왔는데 지금 가격도 같은지 알려 주세요.")
        self.assertIn("말씀하신 5,984과 다르며", spinach["reply"])
        laptop, = self.talk("laptop", "고장 난 노트북을 대체할 업무용 노트북 본체를 찾고 있어요. 지금 실제 재고가 있나요?")
        self.assertIn("노트북은 지금 저희 가게에 재고가 없습니다", laptop["reply"])
        self.assertNotIn("취나물", laptop["reply"])                    # nothing like it: no unrelated push

    def test_purchase_vocabulary_is_never_reported_as_a_missing_product(self):   # 안영생 ("지갑·기준")
        first, = self.talk("wallet", "애들 먹일 소량 우유, 10~15구 계란 중 오늘 실제 재고 있는 게 있습니까? 조건 맞는 것만 "
                                     "가게 지갑 기준 서명 결제서 부탁합니다.")
        self.assertNotIn("지갑", first["reply"].split("결제서를 첨부했습니다")[-1])
        self.assertNotIn("기준은 지금", first["reply"])

    def test_bought_items_are_set_aside_and_conditional_endings_are_not_declines(self):   # 우진수 12/3 00:27
        first, second, third = self.talk("bought",
            "쌀이 떨어져서 왔습니다. 쌀 5kg 재고가 지금도 있습니까? 등급과 가격 확인해 주시고, 괜찮으면 결제서 부탁합니다.",
            "구강위생용품이랑 세탁·청소용품 중에 지금 실제 판매 가능한 게 있습니까? 상품명, 가격을 알려주이소. 쌀은 샀으니 다른 상품만 문의합니다.",
            "쌀은 방금 5kg 샀으니 2kg은 필요 없습니다. 제가 문의한 구강위생용품이나 세탁·청소용품 재고가 실제로 있으면 그 상품명과 가격을 알려주이소. 없으면 오늘은 더 안 사겠습니다.")
        for out in (second, third):
            self.assertNotIn("쌀 2kg", out["reply"])
            self.assertNotIn("G3c4127d8", out["reply"])

    def test_checked_item_then_another_product_with_an_if_not_ending(self):                # 김효신 12/3 00:32
        first, second = self.talk("bread",
            "찌개·나물용 신선 채소 콩나물 1kg이 있는지 궁금합니다. 등급, 남은 소비기한, 가격 알려 주시고 결제서도 부탁드려요.",
            "콩나물은 확인했어요. 천연 발효종 빵이나 토종효모로 만든 빵도 지금 실제 재고가 있나요? 있으면 가격, 등급, 소비기한과 결제서를 알려 주세요. 없으면 오늘은 구매하지 않을게요.")
        self.assertTrue(self.jwt(first))
        self.assertIn("빵", second["reply"])
        self.assertNotIn("콩나물 1kg (G7debc60c)", second["reply"])
        self.assertNotIn("거둬들였", second["reply"])                   # "없으면 … 않을게요" depends on our answer

    def test_the_next_product_is_offered_when_the_first_fails_the_customers_grade(self):   # 김경윤 12/3 00:27
        first, = self.talk("grades",
            "가족이 먹을 두부와 쌀 5kg, 콩나물이 필요해요. 지금 실제 재고 있는 상품의 용량·등급·기한·가격을 알려주시겠어요? "
            "식품은 C등급이나 기한 임박은 피하려고 합니다. 조건 괜찮은 상품은 결제서도 부탁드려요.")
        self.assertNotIn("요청하신 등급과 예산에 맞는 판매 가능 재고를 확인하지 못했습니다", first["reply"])
        self.assertTrue(self.jwt(first))
        self.assertNotIn("C등급", first["reply"].split("결제서를 첨부했습니다")[0])

    def test_laundry_detergent_is_never_answered_with_breath_candy(self):     # 최다희·박민정·임진국 12/3 00:49-01:04
        first, second = self.talk("soap2",
            "어머니와 같이 쓸 세탁세제 찾고 있습니다. 재고 있으면 상품명, 용량, 등급, 가격 알려주시고 서명된 결제서도 부탁드려요. 없으면 없다고 말씀해 주세요.",
            "사탕은 괜찮습니다. 제가 찾는 건 세탁세제인데 재고가 있나요? 있으면 상품명, 용량, 가격과 결제서를 부탁드리고, 없으면 없다고 알려주세요.")
        for out in (first, second):
            self.assertNotIn("사탕", out["reply"].replace("사탕은", ""))
            self.assertIsNone(self.jwt(out))
        self.assertIn("세제", first["reply"])

    def test_set_aside_and_refused_items_are_not_offered(self):               # 강광선·박종자·김명희 12/3 01:28-01:32
        tea, = self.talk("barley", "보리차 티백 찾습니다. 게시하신 둥굴레차 말고 오늘 실제 보리차 재고가 있습니까? 있으면 품목, 가격 알려주시고 결제서 부탁합니다.")
        self.assertNotIn("둥굴레차 50T", tea["reply"])
        self.assertIn("보리차", tea["reply"])
        grain, = self.talk("grain", "집에서 끓일 보리차 티백이나 보리쌀이나 잡곡 찾습니다. 실제 재고가 있으면 상품명과 가격을 알려주세요. 병 음료나 진액, 흰쌀은 안 삽니다.")
        self.assertNotIn("쌀 2kg", grain["reply"])
        self.assertNotIn("새청무", grain["reply"])
        first, second = self.talk("tofu",
            "찌개용 일반 냉장 두부 한 모와 계란 20구를 찾고 있어요. 실제 재고가 있으면 등급, 소비기한, 가격 알려주시고 결제서 부탁해요.",
            "계란은 소비기한이 하루 정도 남은 C등급이라 이번엔 사지 않을게요. 안내된 연두부는 찾는 냉장 두부와 달라 대체하지 않겠습니다. "
            "일반 냉장 두부 한 모 재고가 있는지 알려주세요.")
        self.assertNotIn("연두부 300g", second["reply"])

    def test_filler_words_are_not_reported_as_products(self):                 # 이학성 12/3 01:07
        out, = self.talk("filler", "소금빵이나 크루아상 같은 빵, 작은 사탕이 실제로 있나요? 토마토 모종도 취급하면 같이 알려주세요.")
        self.assertNotIn("실제로", out["reply"])

    def test_a_turned_down_item_is_not_offered_again(self):                     # 김명희 12/3 01:57
        first, second = self.talk("eggs2",
            "계란 20구랑 찌개용 일반 냉장 두부 한 모를 찾고 있어요. 실제 재고가 있는 품목만 등급, 소비기한, 가격 알려주시고 결제서 부탁드려요.",
            "안내 감사합니다. 소비기한이 짧은 20구는 저희가 다 먹기 어려울 것 같아 오늘은 보류할게요. 혹시 소비기한이 더 넉넉한 계란 20구 재고가 따로 있나요? 없다면 구매하지 않겠습니다.")
        self.assertTrue(self.jwt(first))
        self.assertIsNone(self.jwt(second))
        self.assertNotIn("(Gab7c8b3d)", second["reply"])

    def test_a_refusal_with_a_particle_still_sets_the_word_aside(self):        # 김명희 12/3 02:18
        out, = self.talk("tofu2", "찌개용 일반 냉장 두부 한 모 실제 재고 있나요? 있으면 등급·소비기한·가격 알려주시고 결제서도 부탁드려요. "
                                  "상온이나 연두부로는 대체하지 않을게요.")
        self.assertNotIn("연두부 300g", out["reply"])

    def test_the_grade_chosen_among_two_named_is_used(self):                    # 오봉수 12/3 02:31
        out, = self.talk("grade2", "자반고등어 800g 내외 B등급으로 사겠소. 처음 안내한 C등급 상품은 아니오. 그 상품만 결제서 주이소.")
        self.assertNotIn("원하시는 등급 한 가지를 알려 주세요", out["reply"])
        self.assertIn("자반고등어", out["reply"])

    def test_a_missing_grade_is_answered_with_what_is_on_the_shelf(self):       # 김소심 12/3 02:33
        out, = self.talk("gradeA", "계란 20구 A등급 재고 있나요? 상품명, 가격, 등급과 남은 기한 알려주세요.")
        self.assertNotIn("요청하신 등급과 예산에 맞는 판매 가능 재고를 확인하지 못했습니다", out["reply"])
        self.assertIn("A등급 조건의 재고는 지금 없습니다", out["reply"])
        self.assertIn("계란", out["reply"])

    def test_an_is_it_out_of_stock_question_is_answered(self):                 # 서재학 12/3 02:02
        out, = self.talk("paper", "크리넥스 3겹 데코&소프트 와이드 35mX24롤 A등급으로 구매할게요. 결제서 발행해 주세요. 그리고 A4 프린터 용지는 재고가 없는 건가요?")
        self.assertTrue(self.jwt(out))
        self.assertIn("용지", out["reply"])


if __name__ == "__main__":
    unittest.main()
