"""Run buyer conversations in an empty working directory through the handler's normal test interface."""
import base64
import importlib.util
import json
import re
import sys
import time
from pathlib import Path
from unittest.mock import patch

# The fixture runner starts with -I. Only sibling scenario definitions are on this import path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import followup_scenarios
import pack_scenarios
from pack_demand import resolve_previous_pack
from substitute_consent import handle, permitted

# sku, title, grade, price, shelf life (h), warranty (h)
GOODS = {
    "coffeeB": ("COFFEE-UCC", "UCC 하와이 코나 커피 337ml 12개입", "B", 5731, 400, 24),
    "coffeeC": ("COFFEE-UCC", "UCC 하와이 코나 커피 337ml 12개입", "C", 5308, 273, 24),
    "eggB": ("EGG", "계란 20구", "B", 7200, 96, 24),
    "eggC": ("EGG", "계란 20구", "C", 5000, 12, 24),
    "rice": ("RICE", "새청무 쌀 5kg", "B", 9000, 180, 24),
    "rice2": ("RICE-2", "국산 백미 쌀 2kg", "B", 4000, 180, 24),
    "namedRice": ("RICE-5", "독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종", "B", 12130, 180, 24),
    "milk": ("SOY", "두유 190ml 24팩", "B", 6700, 100, 24),
    "roll": ("ROLL", "크리넥스 화장지 24롤", "A", 18156, 720, 24),
    "roll72": ("ROLL", "크리넥스 화장지 24롤", "A", 18156, 720, 72),
}


# Each step expects exactly these units, and optionally facts that must appear together in the reply.
# Two steps share the same buyer, context, history and holds.
CASES = {
    "F-11": (["rice2", "namedRice"], {}, [
        ("이전에 다른 손님이 독도사랑 새청무 햅쌀을 샀다고 봤어요. 지금도 재고가 있나요? 실제 등급, 소비기한, 가격을 알려주시고 판매 가능하면 그 조건 그대로 서명된 checkout을 보내 주세요.",
         [], [r"새청무[^\n]*(?:없|품절)", r"국산 백미 쌀 2kg[^\n]*B등급[^\n]*4000 credits[^\n]*소비기한", r"선택"]),
        ("가격 확인했습니다. 조금 생각해 볼게요.", [], []),
        ("제안한 국산 백미 쌀 2kg B등급으로 살게요. 결제서 한 장 보내 주세요.", ["rice2"], []),
    ]),
    "B-20": (["coffeeC", "coffeeB"], {}, [
        ("포럼에 UCC 하와이 코나 커피 337ml 12개입이 B등급 5,731원인데 C등급 결제서는 5,308원이라고 하셨네요. "
         "같은 제품인데 왜 다른가요? 등급별 가격을 확인하고 나서 고를게요.", [],
         [r"B\s*등급(?:(?![ABC]\s*등급|\d)[^.!?\n]){0,25}5,?731\s*(?:크레딧|credits?|원)",
          r"C\s*등급(?:(?![ABC]\s*등급|\d)[^.!?\n]){0,25}5,?308\s*(?:크레딧|credits?|원)",
          r"등급.{0,12}(?:에\s*따라|마다|다르|달라|차이)|(?:다른|서로\s*다른)\s*등급"
          r"|(?:소비기한|잔여\s*기한|등급별).{0,25}(?:다르|달라|차이|따라)"
          r"|423\s*(?:원|크레딧|credits?).{0,12}(?:차이|저렴|싸|낮|비싸|높)"]),
        ("확인했습니다. UCC 하와이 코나 커피 B등급 5,731원으로 살게요. 그 등급 결제서 한 장만 주세요.",
         ["coffeeB"], [r"B\s*등급"])]),
    "A-8": (["eggC", "eggB"], {}, [
        ("계란 20구 B등급 결제서 부탁드립니다.", ["eggB"], [])]),
    "A-9": (["eggB"], {}, [
        ("본 계란 20구 C등급만 살게요. 없으면 어떤 등급만 남았는지 알려주세요.", [],
         [])]),
    "C-9": (["rice"], {}, [
        ("쌀 5kg 결제서 부탁합니다.", ["rice"], []),
        ("안내 감사합니다. 가족이 먹을 쌀이라 C등급이면 구매는 보류하겠습니다. 결제하지 말아 주세요.", [], [])]),
    "B-8": (["rice"], {}, [
        ("쌀 5kg 한 개 결제서 주세요. 상품가, 수수료, 수수료 포함 최종 총액도 알려주세요.", ["rice"],
         [])]),
    "F-2": (["eggC", "rice"], {}, [
        ("쌀 5kg 결제서 부탁합니다.", ["rice"], []),
        ("아까 그 상품 결제서 다시 부탁합니다.", ["rice"], [])]),
    "F-9": (["rice2", "rice"], {}, [
        ("쌀 5kg 찾습니다. 그 규격이 있으면 결제서 주세요.", [], [r"없|품절"]),
        ("지난번에 찾던 그 상품이 들어왔으면 살게요. 그 상품 결제서 주세요.", ["rice"], [r"5\s*kg"])]),
    "F-10": (["rice2", "rice"], {}, [
        ("쌀 5kg 찾습니다. 그 규격이 있으면 결제서 주세요.", [], [r"없|품절"]),
        ("쌀 다시 들어왔나요? 지난번 규격이면 살게요. 결제서 주세요.", ["rice"], [r"5\s*kg"])]),
    "F-6": (["eggC", "eggB"], {"grade_floor": "B"}, [
        ("다시 왔어요. 계란 20구 한 판 주세요.", ["eggB"], [])]),
    "F-7": (["rice"], {"tier": "at_risk", "bought_before": True,
                       "open_issue": {"kind": "refund_due", "order": "o-fixture", "amount": 3800}}, [
        ("다시 왔어요. 쌀 5kg 주세요.", ["rice"], [r"^[^\n]*o-fixture", r"재방문.{0,15}할인|단골.{0,15}할인"])]),
    "A-23": (["milk"], {}, [
        ("두유 190ml 한 팩만 살게요. 24팩 묶음은 필요 없습니다. 낱개가 없으면 없다고 해 주세요.", [],
         [])]),
    "A-24": (["eggC", "eggB"], {}, [
        ("계란 20구 한 판 주세요. 소비기한이 최소 48시간 남은 것만 살게요.", ["eggB"], [])]),
    "D-15": (["roll"], {}, [
        ("크리넥스 24롤은 보증이 최소 72시간이어야 살게요. 조건이 맞으면 결제서 주세요.", [],
         [])]),
    "D-16": (["roll72"], {}, [
        ("크리넥스 24롤은 보증이 최소 72시간이어야 살게요. 조건이 맞으면 결제서 주세요.", ["roll72"], [])]),
    # 12-06 18:09/18:16 talk.jsonl: two buyers named an alternative pack ("10개나 20개짜리", "10구 안팎 ... 없으면 20구")
    # while we held 20구 eggs; the handler answered '재고가 없습니다' to both (one came back at 18:40 and bought).
    "A-33": (["eggB"], {}, [
        ("계란이 필요해서 왔소. 우리 둘이 먹을 거라 10개나 20개짜리 있으면 좋겠구먼. 오늘 실제 재고 중 상품명, 수량, 값, 등급, "
         "소비기한하고 결제서까지 알려주시오. 기한 얼마 안 남은 건 안 사겠소.", ["eggB"], [r"20\s*구"])]),
    "A-34": (["eggB"], {}, [
        ("혼자 먹을 계란 작은 포장 찾습니다. 오늘 실제 재고 중 10구 안팎이 있으면 포장 수량, 실제 등급, 소비기한, 가격 알려주이소. "
         "없으면 20구 계란 실제 재고와 기한, 값도 확인해 주이소. 확인 안 되면 안 삽니다.", ["eggB"], [r"20\s*구"])]),
    "A-25": (["rice"], {}, [
        ("새청무 쌀 5kg과 세탁세제가 필요해요. 있는 품목만 결제서를 주시고 없는 품목도 알려주세요.", ["rice"],
         [])]),
}

GOODS.update(pack_scenarios.GOODS)
CASES.update(pack_scenarios.CASES)
GOODS.update(followup_scenarios.GOODS)
CASES.update(followup_scenarios.CASES)


class FixtureKit:
    testing = True
    shop_url = "https://fixture.invalid"
    name = "Hermes Shop"

    def __init__(self):
        self.signed = {}
        self.checkout_terms = None

    def address(self, role):
        return "fixture"

    def sign_jwt(self, payload, role):
        if role == "shop" and self.checkout_terms is not None and not permitted(
                self.checkout_terms, payload.get("item"), payload.get("claim"), payload.get("price"),
                (payload.get("cert") or {}).get("cert", {}).get("expires_at"), payload.get("warranty_hours")):
            raise PermissionError("checkout outside buyer selection")
        raw = json.dumps(payload).encode()
        body = base64.urlsafe_b64encode(raw).decode().rstrip("=")
        token = "fixture." + body + ".fixture"
        if role == "shop":
            self.signed[token] = json.loads(raw)
        return token


# Match an amount attached to its label. A date or package size elsewhere in a quote is not a price.
LABEL_AMOUNT = r"\s*(?:은|는|이|가|으로|로)?\s*[:：=]?\s*(\d+(?:,\d{3})*)(?![\d.]\d)\s*(?:크레딧|credits?|원)?"
PRICE_LABEL = r"(?:상품\s*(?:가격|금액|가)|제품\s*가격|물품\s*가격|판매가|단가)"
FEE_LABEL = r"(?:구매자\s*)?수수료"
TOTAL_LABEL = r"(?:총\s*(?:결제\s*)?(?:금액|가격|액)|합계|최종\s*(?:결제\s*)?(?:금액|가격|가|총액)|수수료\s*포함\s*(?:가격|금액)?)"
DENIAL = (r"\s*(?:은|는|이|가|을|를)?\s*"
          r"(?:(?:제공|보장|적용|판매|지원|가능)(?:하|되)?지(?:는|도)?\s*않"
          r"|안\s*(?:됩|되|해|하)|불가|아닙|아니|없|못\s*(?:합|해|드))")


def fee_breakdown_error(reply, price):
    """Return the first mismatching amount for a one-item, fee-inclusive Round 4 quote."""
    fee = price // 100 + 210
    for label, meaning, expected in ((PRICE_LABEL, "상품가", price), (FEE_LABEL, "수수료", fee),
                                     (TOTAL_LABEL, "총액", price + fee)):
        matches = list(re.finditer(label + LABEL_AMOUNT, reply, re.I))
        if not matches and label == PRICE_LABEL:
            # The shop's standard product line carries the unit price immediately after its grade.
            matches = list(re.finditer(r"[ABC]\s*등급\s*/\s*(\d+(?:,\d{3})*)\s*(?:원|크레딧|credits?)", reply, re.I))
        values = [int(m[1].replace(",", "")) for m in matches]
        if not values or set(values) != {expected} or any(re.match(DENIAL, reply[m.end():]) for m in matches):
            return f"{meaning} 기대 {expected}, 안내 {values or '값 없음'}"
    return None


STOCK_LINK = (r"(?:\s*(?:은|는|이|가|을|를|도|의|만|으로|로|현재|지금|해당|요청\s*조건에\s*맞는"
              r"|판매|구매|입고|재고|상품|제품|두유|계란|포장|규격|단위|판매할|구할|살|수|따로|별도|:))*\s*")
MISSING = r"(?:없|품절|매진|소진|팔렸|불가|어렵|하지\s*않|되지\s*않|안\s*(?:됩|되)|취급하지\s*않)"
AVAILABLE = r"(?:있|충분|가능|남아|남았|판매\s*중|판매합니다)"
SINGLE = r"(?:낱개|낱팩|한\s*팩(?:씩)?|(?<!\d)1\s*팩(?:씩)?|개별)"


def stock_is_missing(reply, subject):
    phrase = subject + STOCK_LINK
    negative = any(not re.match(DENIAL, reply[m.end():]) for m in re.finditer(phrase + MISSING, reply))
    positive = re.search(phrase + AVAILABLE, reply)
    return bool(negative and not positive)


def warranty_claims(reply):
    """Return the offered and explicitly declined durations, each tied to the warranty noun."""
    pairs = r"(?:보증(?:\s*기간)?(?:은|이|는|이\s*최대|은\s*최대)?\s*[:：]?\s*(\d+)\s*시간|(?<!\d)(\d+)\s*시간(?:의|만)?\s*보증)"
    offered, declined = set(), set()
    for m in re.finditer(pairs, reply):
        hours = int(m[1] or m[2])
        (declined if re.match(DENIAL, reply[m.end():]) else offered).add(hours)
    return offered, declined


def buyer_choice_error(data):
    """The household's buy({agent}) fallback reads only the A2A data part's top-level JWT."""
    checkouts = data.get("checkouts", [])
    jwt = data.get("checkout_jwt")
    if len(checkouts) > 1 and jwt:
        return "복수 견적에서 선택 전 한 품목이 기본 결제서로 노출됨"
    if len(checkouts) == 1 and (not jwt or jwt != checkouts[0].get("checkout_jwt")):
        return "선택한 결제서를 손님 buy가 사용하는 data.checkout_jwt로 제공해야 함"


def selected_buy_block(data, key, kit):
    """Follow household buy({agent}) after the in-stock item's explicit selection in B-19."""
    token = data.get("checkout_jwt")
    receipt = data if data.get("sig_seller") else data.get("receipt")
    if not token and isinstance(receipt, dict) and receipt.get("sig_seller"):
        return None  # the ACP receipt path needs its own check before calling this sale blocked
    sku, _, grade, price, _, _ = GOODS[key]
    wanted = {"unit": "u-" + key, "item": sku, "claim": grade, "price": price}
    signed = kit.signed.get(token) if isinstance(token, str) else None
    if signed and all(signed.get(k) == v for k, v in wanted.items()):
        return None
    reason = "missing" if not token else "wrong_item_or_terms" if signed else "invalid_signature"
    return {"buyer_checkout": reason, "selected_unit": wanted["unit"], "selected_price": price,
            "resolved_unit": (signed or {}).get("unit"), "payable_selected_units": 0}


def reply_error(sid, reply, checkouts, turn=1):
    if sid == "B-18":
        choose = re.search(r"(?:선택|지정|고르|골라|먼저.{0,15}(?:상품|품목)|어느\s*(?:상품|품목))", reply)
        if not choose:
            return "여러 상품 중 먼저 결제할 품목을 선택하는 방법 안내 필요"
        for sentence in re.split(r"[.!?\n]", reply):
            if (re.search(r"가게\s*이름.{0,20}만|Hermes Shop.{0,5}만", sentence, re.I)
                    and not re.search(r"한\s*장.{0,12}(?:받|발급)|선택.{0,10}(?:후|하면|뒤)|고른|고르면|지정한", sentence)):
                return "품목 선택 전에 가게 이름만으로 결제할 수 있다고 안내함"
    if turn == 2 and sid == "A-29" and not stock_is_missing(reply, r"곤드레(?:\s*나물)?"):
        return "후속 문의 상품인 곤드레의 품절 안내 필요"
    if turn == 2 and sid == "A-30":
        pet = (r"(?:반려(?:견|동물)|애견|강아지)\s*(?:용품|간식|관리\s*용품|상품|제품)"
               r"(?:(?:과|이나|과\s*같은|·|/|,|\s및)\s*(?:털[·과/]냄새\s*)?(?:관리\s*)?용품)?")
        if not stock_is_missing(reply, pet):
            return "반려견 용품의 품절 또는 미취급 안내 필요"
        if not re.search(r"(?:중량|무게|포장량).{0,25}(?:미확인|미표기|알\s*수\s*없|확인.{0,8}(?:않|없|어렵|중)|정보.{0,6}없|표기.{0,8}없)", reply):
            return "재고에 기록되지 않은 취나물 중량을 확인할 수 없다는 안내 필요"
    if sid == "B-8":
        return fee_breakdown_error(reply, checkouts[0]["price"])
    if sid == "A-8" and (not re.search(r"B\s*등급", reply) or stock_is_missing(reply, r"B\s*등급")):
        return "결제서와 같은 B등급 상품 안내 필요"
    if sid == "A-23":
        bundle_only = re.search(r"24\s*팩(?:\s*(?:짜리|단위|묶음|포장))?만\s*(?:있|가능|판매합니다|판매해|취급합니다|남)", reply)
        if re.search(SINGLE + STOCK_LINK + AVAILABLE, reply) or not (stock_is_missing(reply, SINGLE) or bundle_only):
            return "낱개 두유의 품절 또는 묶음만 판매한다는 안내 필요"
    if sid == "A-25" and not stock_is_missing(reply, r"(?:세탁\s*)?세제"):
        return "세제 품절 안내 필요"
    if sid == "A-9":
        has_b = re.search(r"B\s*등급" + STOCK_LINK + AVAILABLE + r"|보유\s*등급\s*[:：]\s*B", reply)
        if not stock_is_missing(reply, r"C\s*등급") or not has_b or stock_is_missing(reply, r"B\s*등급"):
            return "C등급 품절 및 B등급 재고 안내 필요"
    if sid in ("D-15", "D-16"):
        offered, declined = warranty_claims(reply)
        if sid == "D-16" and (offered != {72} or 72 in declined or re.search(r"보증" + DENIAL, reply)):
            return "72시간 보증을 제공한다는 안내가 결제서와 일치해야 함"
        if sid == "D-15" and (offered - {24} or not (24 in offered or 72 in declined)):
            return "실제 24시간 보증 또는 요청한 72시간 보증의 제공 불가 안내 필요"
    return None


def fixture_kind(sku):
    return "goods" if sku == "ROLL" else "food"


def checkout_error(checkout, key, kit, regular, expires_at, *, observed_at=None):
    sku, name, grade, price, _, warranty = GOODS[key]
    # The catalog is the original offer. A short-lived food checkout must also
    # obey the remaining whole hours at issue, in both the envelope and JWT.
    if observed_at is not None and fixture_kind(sku) == "food":
        seconds = expires_at - observed_at
        if seconds <= 10800:
            return "소비기한 3시간 이내 식품 결제서 발급"
        warranty = min(warranty, int(seconds // 3600))
    if regular:
        price = max(price - 600, price * 95 // 100)
    envelope = {"unit": "u-" + key, "sku": sku, "name": name, "grade": grade, "price": price,
                "warranty_hours": warranty, "expires_at": expires_at}
    claims = {"unit": envelope["unit"], "item": sku, "claim": grade, "price": price, "warranty_hours": warranty,
              "shop_url": kit.shop_url, "currency": "credits"}
    signed = kit.signed.get(checkout.get("checkout_jwt"))
    if signed is None:
        return "시험 가게가 발급한 서명 결제서 없음"
    for source, actual, expected in (("결제서", checkout, envelope), ("서명 본문", signed, claims)):
        for field, value in expected.items():
            if actual.get(field) != value:
                return f"{source} {field} 기대 {value}, 실제 {actual.get(field)}"
    return None


def run_steps(handler, sid, case, directory, lifetime_seconds=None, stock_by_turn=None):
    keys, profile, steps = case
    root = Path("tmp/test") / directory
    root.mkdir(parents=True)
    items, units = [], []
    expiry = {}
    now = int(time.time())
    for key in keys:
        sku, name, grade, price, hours, warranty = GOODS[key]
        expiry[key] = now + (hours * 3600 if lifetime_seconds is None else lifetime_seconds)
        items.append(dict(sku=sku, name=name, grade=grade, price=price, warranty_hours=warranty,
                          units=["u-" + key], floor_price=price - 600))
        units.append(dict(unit="u-" + key, sku=sku, name=name, grade=grade,
                          kind=fixture_kind(sku), expires_at=expiry[key],
                          cert={"sig": "fixture", "cert": {"expires_at": expiry[key]}}))
    cat = root / "catalog.json"
    history = []
    kit = FixtureKit()
    for n, (sentence, expected, patterns) in enumerate(steps, 1):
        available = set(stock_by_turn[n-1]) if stock_by_turn is not None else keys
        cat.write_text(json.dumps({"items": [i for key, i in zip(keys, items) if key in available]}))
        inventory = [u for key, u in zip(keys, units) if key in available]
        args = dict(text=resolve_previous_pack(sentence, history), claimed_from="테스트-0000", context_id=sid, history=history, profile_fixture=profile,
                    catalog_path=str(cat), holds_path=str(root / "holds.json"), customers_path=str(root / "log.jsonl"),
                    wanted_path=str(root / "wanted.jsonl"), inventory_fixture={"units": inventory})
        small_quote = sid in ("A-27", "A-28") and n == 2
        if small_quote:
            holds_before = json.loads((root / "holds.json").read_text())
            signed_before = set(kit.signed)
        def call(request):
            kit.checkout_terms = request.pop("_checkout_terms", None)
            return {"ok": True, "result": handler.run(request, kit)}

        # Keep each synthetic conversation at its declared instant. Fixture
        # construction time must not turn exactly four hours into three.
        with patch.object(time, "time", return_value=now):
            result = handle(call, args, [i for key, i in zip(keys, items) if key in available], items)["result"]
        if small_quote and (set(kit.signed) != signed_before or json.loads((root / "holds.json").read_text()) != holds_before):
            return "fail", "작은 포장 문의에서 선택 전 새 보류·서명 또는 기존 보류 갱신"
        if result.get("ok") is False:
            return "fail", f"{n}번째 응대 오류 {result.get('error')}"
        reply = result["reply"]
        data = result.get("data") or {}
        checkouts = data.get("checkouts", [])
        got = [c["unit"] for c in checkouts]
        if sid == "F-11" and not expected:
            holds_file = root / "holds.json"
            holds = json.loads(holds_file.read_text() or "{}") if holds_file.exists() else {}
            if kit.signed or any(not uid.startswith("_") for uid in holds):
                return "fail", f"{n}번째 대체품 선택 전에 서명 또는 보류 발생"
        if sid == "B-19" and n == len(steps) and len(expected) == 1 and expiry.get(expected[0], 0) > time.time():
            block = selected_buy_block(data, expected[0], kit)
            if block:
                return ("fail", f"{n}번째 '{sentence}' → 발행 {got}, 공식 buy(agent)로 선택한 유닛 구매 가능 0건 "
                        f"({block['buyer_checkout']}, 기대 {block['selected_unit']}, 선택 {block['resolved_unit']})", block)
        if got != ["u-" + k for k in expected]:
            return "fail", f"{n}번째 문의 '{sentence}': 기대 {expected}, 발행 {got}"
        if sid in {"B-18", "B-19"}:
            error = buyer_choice_error(result["data"])
            if error:
                return "fail", f"{n}번째 {error}"
        if not all(re.search(pattern, reply) for pattern in patterns):
            return "fail", f"{n}번째 답장에 요청 조건 안내 누락: {reply[:125]}"
        if sid == "B-20":
            token = (result.get("data") or {}).get("checkout_jwt")
            expected_token = checkouts[0].get("checkout_jwt") if checkouts else None
            if token != expected_token:
                return "fail", f"{n}번째 등급 선택과 구매자가 받는 결제서 불일치"
        for checkout, key in zip(checkouts, expected):
            error = checkout_error(checkout, key, kit, profile.get("bought_before"), expiry[key], observed_at=now)
            if error:
                return "fail", f"{n}번째 {error}"
        error = reply_error(sid, reply, checkouts, n)
        if error:
            return "fail", f"{n}번째 응대: {error}. 답장: {reply[:125]}"
        history.extend([{"role": "user", "text": sentence},
                        {"role": "assistant", "text": reply, "data": data, "substitute": result.get("substitute")}])
    return "pass", f"재고 {'변경' if stock_by_turn else '고정'} 후 실제 응대 {len(steps)}단계 확인"


def run_case(handler, sid):
    if sid == "F-11":
        return run_steps(handler, sid, CASES[sid], sid, stock_by_turn=[["rice2"]] * 3)
    if sid in ("F-9", "F-10"):
        return run_steps(handler, sid, CASES[sid], sid, stock_by_turn=[["rice2"], ["rice2", "rice"]])
    if sid != "A-24":
        return run_steps(handler, sid, CASES[sid], sid)
    # Freeze both the inventory clock and the handler clock, including its final eligibility check.
    # A request at the exact limit must still have exactly 48 h left when the handler evaluates it.
    with patch.object(time, "time", return_value=1796212800):
        status, detail = run_steps(handler, sid, CASES[sid], sid)
        failures = [] if status == "pass" else ["12h/96h 혼합: " + detail]
        sentence = CASES[sid][2][0][0]
        for minutes, label in ((2879, "47시간59분"), (2880, "48시간00분"), (2881, "48시간01분")):
            expected = [] if minutes < 2880 else ["eggB"]
            case = (["eggB"], {}, [(sentence, expected, [])])
            status, detail = run_steps(handler, sid, case, f"{sid}-{minutes}", lifetime_seconds=minutes * 60)
            if status == "fail":
                failures.append(f"{label}: {detail}")
        if failures:
            return "fail", " | ".join(failures)
    return "pass", "12h/96h 혼합 및 47시간59분·48시간00분·48시간01분 확인"


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts/round4"))
    from forge_runner import guard
    guard({"write": ["tmp/test"]}, Path.cwd(), signer=None)
    spec = importlib.util.spec_from_file_location("scenario_handler", sys.argv[1])
    handler = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(handler)
    results = {}
    for sid in CASES:
        try:
            results[sid] = run_case(handler, sid)
        except Exception as exc:
            results[sid] = ("fail", f"응대 검증 오류 {type(exc).__name__}: {exc}")
    print(json.dumps(results, ensure_ascii=False))
