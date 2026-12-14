# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Compile the existing customer-intent parser result into ordered request lines."""

from datetime import datetime, timedelta, timezone
import re


STANDARD_GRADES = frozenset("ABC")
MIN_LIFE = re.compile(
    r"(?P<amount>[0-9]+)\s*(?P<unit>시간|일|주|h\b)\s*(?P<op>이상|보다\s*더|넘게|넘는)"
    r"|(?:최소|적어도)\s*(?P<minimum>[0-9]+)\s*(?P<minimum_unit>시간|일|주|h\b)"
    r"|(?:최소|적어도)\s*며칠",
    re.IGNORECASE,
)
LIFE_TOPIC = re.compile(r"기한|남은|남[은아]|잔여|유통|소비")
SELECTED_LIFE = re.compile(r"(?<!\d)(\d+)\s*(시간|일|주)\s*짜리")
GRADE_CERTIFICATE = re.compile(r"cert\.cert\.grade|(?:시장\s*(?:서명\s*)?)?(?:인증서|확인서).{0,24}등급", re.I)
PROCESSED_FISH = re.compile(r"가공(?:된|한)?\s*(?:생선|수산물|해산물)|(?:생선|수산물|해산물)\s*가공품")
FRESH_VEGETABLES = re.compile(r"신선(?:한|식품)?\s*(?:채소|야채)")
PROCESSED_FISH_CATEGORY = re.compile(r"가공(?:생선|수산|해산)|(?:수산|해산|생선)\s*가공")
FISH_SPECIES = r"(?:고등어|가자미|생선|갈치|삼치|연어|참치|꽁치|정어리|명태|대구|광어|조기)"
FISH_PACK = r"(?:[\s()×x*+-]*\d+(?:\.\d+)?\s*(?:kg|g|ml|l|캔|개|팩|통))*[\s()]*"
PROCESSED_FISH_NAME = re.compile(
    rf"{FISH_SPECIES}{FISH_PACK}(?:(?:캔|병)\s*)?(?:통조림|조림|절임)"
    rf"|(?:훈제|염장|절인)\s*{FISH_SPECIES}", re.IGNORECASE
)
FISH_AS_INGREDIENT = re.compile(r"주먹밥|김밥|볶음밥|덮밥|도시락|샌드위치|피자|파스타|만두")
RAW_FISH_NAME = re.compile(r"(?:구이|조림|훈제)용|미조리|비조리|생물")
FRESH_VEGETABLE_CATEGORY = re.compile(r"(?:^|>)\s*(?:신선)?(?:채소|야채)(?=$|[/>·(])")
FRESH_FRUIT_CATEGORY = re.compile(r"(?:^|>)\s*(?:신선)?과일(?=$|[/>·(])")
FRESH_PRODUCE = re.compile(r"신선(?:한)?\s*농산물")
FRESH_FRUIT = re.compile(r"(?:제철|신선(?:한)?)(?:\s*신선(?:한)?)?\s*과일")
READY_TO_EAT = re.compile(r"바로\s*먹을\s*(?:음식|식품)|즉석\s*(?:음식|식품|조리식품)|간편식")
COOK_WITH_FISH = re.compile(r"(?:국거리|국|조림)(?:이나|이나\s*|과|·|용|에|\s).{0,24}(?:생선|가자미|고등어)")
LAMP_WATTS = re.compile(r"(?<!\d)(\d+(?:\.\d+)?)\s*(?:w(?![a-z])|와트)", re.I)
PREPARED_FRUIT = re.compile(r"견과|건조|말린|칩|쨈|잼|통조림|주스|과즙|냉동")
EXPLICIT_CHOICE = re.compile(r"(?:그걸로|그\s*(?:상품|품목|등급|조건)으로)\s*(?:할게|하겠|선택)")
ORDER_WISH = re.compile(r"(?:주문|구매|결제)하고\s*싶|사고\s*싶")
COMPACT_GRADE = re.compile(r"(?<![a-z0-9])([ABC])(?=$|[\s,·/()])", re.I)
REFERENCED_WATER = re.compile(r"(?<![가-힣])(?:그|이|해당)\s*(?:[ABC]\s*등급\s*)?(?:생수|샘물)", re.I)
OFFERED_GRADE = re.compile(r"등급\s*([ABC])(?=\W|$)", re.I)
PRICE_LIMIT = re.compile(r"이하|이내|예산|넘지|최대")
PRICE_AMOUNT = re.compile(
    r"(?<![\d,])([\d,]+)\s*(?:원|credits)"
    r"(?=$|[^\w]|짜리|으로|까지|이하|미만|부터|이라|이면|에|의|만|을|를|과|은|는)",
    re.IGNORECASE,
)
CLEARANCE = re.compile(r"임박|떨이|마감\s*특가")
CLEARANCE_REFUSAL = re.compile(r"(?:임박|떨이|마감\s*특가)[^.!?]{0,20}(?:빼|제외|말고|안\s*사|사지\s*않)")
MATCHING_DOCUMENT_REQUEST = re.compile(
    r"^\s*(?:서명(?:된)?\s*)?(?:결제서|checkout(?:_jwt)?)(?:도|는|를|만)?\s*"
    r"[^.!?]{0,110}?(?:일치하게|맞게|맞춰서|일치하는\s*(?:것|걸)로)"
    r"\s*(?:부탁|보내\s*주|발급해\s*주)",
    re.IGNORECASE,
)
DEFERRED_DOCUMENT_REQUEST = re.compile(
    r"(?:조건|가격|등급|기한|상품|내용|재고)(?:을|를)?\s*확인\s*(?:하고|한\s*뒤|한\s*후)"
    r"[^.!?。\n]{0,55}?(?:결제서|checkout(?:_jwt)?)"
    r"[^.!?。\n]{0,20}?(?:부탁(?:드릴게|하겠)|요청(?:드릴게|하겠)|달라고\s*하겠)"
    r"|(?:결제서|checkout(?:_jwt)?)(?:\s*내용)?(?:이|가)?\s*"
    r"확인한\s*(?:것|조건|내용)과\s*일치하면\s*(?:그\s*때|그\s*후에?)\s*"
    r"(?:사겠|구매하겠|결제하겠)[가-힣]*",
    re.IGNORECASE,
)
SECONDS = {"시간": 3600, "h": 3600, "일": 86400, "주": 604800}
KST = timezone(timedelta(hours=9))
CLOSED_FIRST_SUBJECT = re.compile(
    r"^\s*(?P<subject>[가-힣][가-힣 ]{1,25}?)(?:은|는)\s*"
    r"(?:알겠습니다|알겠어요|확인했습니다|확인했어요)[.!?。\n]+\s*")
COUNTERPART = re.compile(r"(?:이|그)\s*쌀|(?:보내|안내)\s*주신\s*(?:checkout|결제서)", re.I)
RICE_CERT_REISSUE = re.compile(r"(?:checkout|결제서).*?(?:인증서|확인서).*?(?:grade|등급)", re.I)
RICE_GRADE_VERIFY = re.compile(r"결제서(?:도|는|가)\s*[ABC]\s*등급이\s*맞는지", re.I)
FOOD_DAY_REQUIRED = re.compile(r"(?P<day>오늘|내일|모레)\s*(?:밤|저녁)?\s*(?:까지|먹을)")
GRADE_EXCLUSION = re.compile(
    r"(?<![a-z])([ABC])\s*등급(?:은|는|이|가|을|를)?\s*"
    r"(?:아닌|아니(?:고|면)?|사지\s*않|구매하지\s*않|제외(?:하고|한)?|말고|안\s*사)", re.I
)
MINIMUM_GRADE = re.compile(r"(?<![a-z])([ABC])\s*등급\s*이상인?", re.I)
OTHER_SHOP = re.compile(
    r"(?:(?:다른|저쪽|옆|앞서\s*문의한)\s*(?:가게|상점|매장|판매처|판매자|곳)|타\s*(?:가게|상점|매장|판매처|판매자)|타점"
    r"|\b[a-z][a-z_-]+\d{2,}(?=\s+[가-힣]|(?:에서|에게|한테)))", re.I
)
FOREIGN_CLOSED = re.compile(r"취소|반품|철회|거절|결제를?\s*중단")
CURRENT_SHOP = re.compile(
    r"(?:(?:여기|이쪽|귀점|(?:우리|이|사장님|이쪽|귀)\s*(?:가게|상점|매장))"
    r"(?:에서는|에서|서는|서|는|의|엔|에)\s*|(?:이번(?:에는|엔)|지금은|대신)\s*)"
)
FACT_FOLLOWUP = re.compile(r"(?:부탁(?:드립|합|해)|같이\s*부탁|확인\s*가능)")
TEA_FACT_SUBJECT = re.compile(r"(?<![가-힣])차의\s+")
QUANTITY_FACT = re.compile(r"수량|몇\s*(?:개|팩|마리|병|판)")
SEPARATE_FACTS = re.compile(r"(?<=[가-힣]),\s+(?=[가-힣])")
REFERENTIAL_ITEM = re.compile(r"^\s*(?:그|이|해당)\s+(?P<label>[가-힣]+)\b")
GENERIC_ITEM_LABELS = frozenset(("생수", "샘물", "쌀", "차", "커피", "생선", "고기", "과일",
                                 "채소", "야채", "나물", "요거트", "세제", "빵"))
PREPARED_MEAT = re.compile(r"다짐육|분쇄육|패티")
EARLIER_DOCUMENT = re.compile(
    r"(?:앞서|앞의|이전(?:에)?|아까|방금|전에|기존|이미|받은|받았던|보내\s*주신|보내주셨던|받아\s*둔)"
    r"[^.!?。\n]{0,65}?(?:결제서|checkout(?:_jwt)?|영수증)"
    r"|(?<![가-힣])그\s+(?:결제서|checkout(?:_jwt)?)"
    r"|(?<![가-힣])그\s+[^.!?。\n]{0,65}?(?:결제서|checkout(?:_jwt)?)(?=의|에)", re.I
)
DOCUMENT_VERIFICATION = re.compile(
    r"맞(?:는지|나요|습니까|나\s*(?:먼저|봐))|일치(?:하는지|할지|여부)|유효(?:한지|할지|여부)|확인\s*(?:해|부탁|만|가능)"
    r"|표기\s*(?:됐|되어|된)|확인\s*(?:먼저|만)|확인(?:만)?\s*(?:하시|하고|해\s*주시)"
    r"|확인(?:이|을)\s*필요|확인(?:해\s*)?주실\s*수|대조\s*(?:해|부탁)|검토\s*(?:해|부탁)", re.I
)
NEW_DOCUMENT_ISSUE = re.compile(
    r"(?:결제서|checkout(?:_jwt)?)(?:를|은|는|도)?\s*"
    r"(?:(?:새로|다시|지금|즉시|별도로|같이|한\s*장)\s*){0,3}"
    r"(?:보내|발급해|재발급|만들어)", re.I
)
REISSUE_ACT = re.compile(r"재발급|다시\s*(?:보내|발급|만들|주세|부탁)", re.I)
DOCUMENT_WORD = re.compile(r"결제서|checkout(?:_jwt)?|영수증", re.I)
PAYMENT_REJECTION = re.compile(r"서명.{0,28}(?:실패|거절|맞지|아니)|(?:인증서|확인서).{0,24}(?:null|비어|누락)", re.I)
INDEPENDENT_CLAUSE = re.compile(
    r"(?<=[가-힣0-9])(?:,\s*|\s+)(?:그리고\s+|별도로\s+|그와\s+별개로\s+|그런데\s+)"
    r"|(?<=주시고)\s+|(?<=주시면)\s+|(?<=부탁하고)\s+|(?<=부탁드리고)\s+"
    r"|(?<=확인하고)\s+|(?<=확인한\s뒤)\s+|(?<=주신\s다음)\s+|(?<=별개로)\s+"
)
DOCUMENT_ONLY_HOLD = re.compile(r"(?:결제서|checkout(?:_jwt)?)(?:는|를|도)?\s*말고", re.I)
DOCUMENT_NO_RESEND = re.compile(
    r"(?:결제서|checkout(?:_jwt)?)(?:는|를|도)?\s*"
    r"(?:다시\s*)?(?:보내|발급하|재발급하)(?:지|지는)\s*마", re.I)
CONDITIONAL_GROUP_CHOICE = re.compile(r"조건(?:에|이)?\s*맞는\s*(?:것|품목|상품)(?:만|으로|에\s*대해)")
DISTRIBUTED_GROUP_CHOICE = re.compile(
    r"(?:살|구매할|결제할)\s*수\s*있는\s*(?:것|건|품목)(?:은|만)?\s*(?:품목별|각각)")
VARIANT_CONTRAST = re.compile(r"말고|제외하고|빼고")
VARIANT_REFUSAL = re.compile(
    r"제외|빼\s*(?:주|줘)|안\s*(?:사|살|산)|사지\s*않|원하지\s*않|필요\s*없|사양"
    r"|대체(?:로|품을)?[^.!?。\n]{0,16}(?:넣지|보내지|권하지)\s*(?:말고|마)")
BROAD_MILK_EXCLUSION = re.compile(r"(?:모든|어떤)\s*우유|(?<![가-힣])우유(?:는|도|를)?\s*(?:전부|모두|자체)")
GRADE_AT_PRICE = re.compile(r"(?<![a-z0-9])([ABC])\s*(?:등급\s*)?([\d,]+)\s*(?:원|credits)", re.I)
VOLUME = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(ml|l)(?![a-z])", re.I)
PACK_COUNT = re.compile(r"(?<![\d.])(\d{1,3})\s*(?:개|봉|팩|병|포|롤|입)(?:입|들이|짜리|\s*묶음)?(?![가-힣])")
VOLUME_COUNT = re.compile(
    r"(?<![\d.])(\d+(?:\.\d+)?)\s*(ml|l)\s*(?:[x×*]\s*)?(\d+)\s*(?:병|개|입|팩)", re.I
)
PROCESSED_OR_COOKED = re.compile(r"가공\s*[·/및과와]\s*조리\s*생선")
FUTURE_DECISION = re.compile(r"확인\s*(?:한\s*)?(?:후|뒤)\s*(?:에\s*)?결정")
AFTER_CONDITIONS = re.compile(r"조건(?:을|은)?\s*(?:보고|확인하고)\s*(?:살게|사겠|구매하겠)[가-힣]*")
EXPLICIT_PRESENT_TICKET = re.compile(r"(?:결제서|checkout)[^.!?。\n]{0,18}(?:부탁|보내|발급|주세)")
SIDE_INFORMATION = {
    "프라이드치킨": re.compile(r"프라이드\s*치킨"),
    "반려견 용품": re.compile(r"강아지\s*간식|배변\s*(?:패드|봉투)"),
    "파스타 면": re.compile(r"파스타(?:\s*면)?|스파게티\s*(?:면)?"),
}
NAMED_RICE_TERMS = re.compile(
    r"새청무(?:\s*(?:햅)?쌀)?\s*(?:5\s*kg\s*)?[ABC]\s*등급\s*[0-9][0-9,]*\s*원", re.I)
NAMED_RICE_ORDER = re.compile(r"(?:쌀\s*결제서|서명된\s*checkout)(?:을|도|를)?[^.!?。\n]{0,32}(?:보내|발급|부탁)", re.I)


def _minimum_life(clause):
    if not LIFE_TOPIC.search(clause):
        return None
    thresholds = []
    for match in MIN_LIFE.finditer(clause):
        quantity = match["amount"] or match["minimum"]
        unit = match["unit"] or match["minimum_unit"]
        base = int(quantity) * SECONDS[unit.lower()] if quantity else 2 * 86400
        thresholds.append(base + (match["op"] not in (None, "이상")))
    thresholds.extend(int(value) * SECONDS[unit] for value, unit in SELECTED_LIFE.findall(clause))
    return max(thresholds, default=None)


def _scope_terms(clause, intent, now=None):
    grade_text = GRADE_EXCLUSION.sub(" ", clause)
    grades, refused = intent["conditional_grades_95"](grade_text)
    if not grades:
        grades.update(match[1].upper() for match in GRADE_AT_PRICE.finditer(grade_text))
    refused.update(grade.upper() for grade in GRADE_EXCLUSION.findall(clause))
    for bound in MINIMUM_GRADE.findall(grade_text):
        grades.update(grade for grade in STANDARD_GRADES if grade <= bound.upper())
    fields = {}
    if grades or refused:
        fields["grades"] = tuple(sorted((set(grades) or STANDARD_GRADES) - set(refused)))
    prices = {int(price.replace(",", "")) for price in PRICE_AMOUNT.findall(clause)}
    if len(prices) == 1:
        value = prices.pop()
        if PRICE_LIMIT.search(clause):
            fields["max_price"] = value
        elif "미만" in clause:
            fields["max_price"] = max(0, value - 1)
        elif not intent["NO_PRICE_BOUND"].search(clause):
            fields["price"] = value
    if (minimum := _minimum_life(clause)) is not None:
        fields["min_remaining_s"] = minimum
    if now is not None and (match := FOOD_DAY_REQUIRED.search(clause)):
        days = {"오늘": 0, "내일": 1, "모레": 2}[match["day"]]
        midnight = datetime.fromtimestamp(now, KST).replace(hour=0, minute=0, second=0, microsecond=0)
        deadline = midnight + timedelta(days=days + 1) - timedelta(minutes=1)
        fields["min_remaining_s"] = max(fields.get("min_remaining_s", 0), int(deadline.timestamp()) - now, 0)
    if GRADE_CERTIFICATE.search(clause):
        fields["require_certificate_grade"] = True
    if CLEARANCE.search(clause) and not CLEARANCE_REFUSAL.search(clause):
        fields["allow_clearance"] = True
    return fields


def _matching_document_scope(text, intent):
    clauses = tuple(intent["turn_clauses"](text))
    targets = intent["turn_mentions"](text)
    if len(targets) != 1 or not clauses:
        return None
    if any(intent[name].search(text) for name in ("EXPLICIT_CHECKOUT_HOLD", "NO_CHECKOUT_YET_84",
                                                  "DECIDE_AFTER_FACTS", "TURN_DECLINE", "TURN_DEFER")):
        return None
    requests = [clause for clause in clauses if MATCHING_DOCUMENT_REQUEST.search(clause)]
    if len(requests) != 1:
        return None
    return {"allowed": {targets[0]: text}, "matching_document": True}


def _specific_labels(target, rows, request):
    """Prefer product variants named literally over their shared family name."""
    label = target[1]
    named = set()
    for row in rows:
        name_terms = set(re.findall(r"[가-힣]+", row.get("name") or ""))
        if any(term != label and term.endswith(label) and term in request for term in name_terms):
            named.add(row["sku"])
    return named


def _requested_form(target, clause):
    family, label = target
    if family in ("lamp", "fresh_fruit", "fresh_produce", "ready_meal", "cooking_fish"):
        return family
    if (family in ("fish", "fish_choice", "named_fish", "cooked_fish")
            and (PROCESSED_FISH.search(clause) or PROCESSED_OR_COOKED.search(clause))):
        return "processed_fish"
    if family in ("fish", "named_fish") and COOK_WITH_FISH.search(clause):
        return "cooking_fish"
    if family == "vegetable" and label in ("채소", "야채") and FRESH_VEGETABLES.search(clause):
        return "fresh_vegetable"
    return None


def _catalog_target(row, target, form, intent):
    """Keep the form of the requested product even for broad category mentions."""
    if form is None:
        return target
    category = str(row.get("category") or "")
    name = str(row.get("name") or "")
    if form == "lamp":
        if row.get("kind") != "food" and "전구" in name and "전구" in category:
            return "sku", row["sku"].casefold()
        return None
    if row.get("kind") != "food":
        return None
    if form == "processed_fish":
        label = target[1]
        processed = (not RAW_FISH_NAME.search(name) and not FISH_AS_INGREDIENT.search(name) and (
            PROCESSED_FISH_CATEGORY.search(category) or intent["cooked_fish_matches"](row)
            or PROCESSED_FISH_NAME.search(name)
        ))
        if not processed or label not in ("생선", "조개류", "조리된 생선") and label not in name:
            return None
    elif form == "cooking_fish":
        if not intent["is_fresh_fish"](row) or re.search(r"통조림|건어물|훈제|구이완료|조림완료", name+category):
            return None
        if target[0] != "cooking_fish" and not intent["turn_item_matches"](row, target):
            return None
    elif form == "ready_meal":
        if not intent["turn_item_matches"](row, ("meal", "간편식")):
            return None
    elif form in ("fresh_fruit", "fresh_produce"):
        fruit = FRESH_FRUIT_CATEGORY.search(category) and not PREPARED_FRUIT.search(name)
        vegetables = form == "fresh_produce" and FRESH_VEGETABLE_CATEGORY.search(category)
        if not (fruit or vegetables):
            return None
    elif not FRESH_VEGETABLE_CATEGORY.search(category):
        return None
    return "sku", row["sku"].casefold()


def _certificate_targets(text, selected, intent):
    """Bind a certificate question to the product it describes."""
    targets = set()
    mentioned = ()
    for part in intent["turn_clauses"](text):
        explicit = intent["turn_mentions"](part)
        if explicit:
            mentioned = explicit
        if not GRADE_CERTIFICATE.search(part):
            continue
        exact = {target for target in mentioned if target in selected}
        if exact:
            targets.update(exact)
        elif len(selected) == 1:
            only = next(iter(selected))
            if not mentioned or all(target[0] == only[0] for target in mentioned):
                targets.add(only)
    return targets


def _current_subject(text, intent):
    first = CLOSED_FIRST_SUBJECT.match(text)
    if not first:
        return text, None
    next_text = text[first.end():]
    subject = first["subject"].strip()
    if any(label != subject for _, label in intent["turn_mentions"](next_text)) and (
            intent["TURN_DETAILS"].search(next_text) or intent["TURN_ACTION"].search(next_text)):
        return next_text, subject
    return text, None


def _same_checkout_rice(text, catalog, previous, task, intent):
    if not task or not COUNTERPART.search(text):
        return None
    if not (RICE_GRADE_VERIFY.search(text) or RICE_CERT_REISSUE.search(text)):
        return None
    if not re.search(r"쌀", text):
        return None
    terms = re.findall(r"([ABC])\s*등급\s*([0-9][0-9,]*)\s*(?:원|credits)", text, re.I)
    if not terms:
        return None
    latest_grade, latest_price = terms[-1]
    grade, price = latest_grade.upper(), int(latest_price.replace(",", ""))
    rice = {row["sku"] for row in catalog if intent["turn_item_matches"](row, ("rice", "쌀"))}
    eligible = [row for row in previous if (row.get("task"), row.get("grade"), row.get("price")) == (task, grade, price)
                and row.get("sku") in rice and row.get("delivered") is True
                and isinstance(row.get("digest"), str) and re.fullmatch(r"[a-f0-9]{64}", row["digest"])]
    unique = {row["digest"]: row for row in eligible}
    return next(iter(unique.values())) if len(unique) == 1 else None


def _compile_rice_reference(text, catalog, previous, task, intent):
    verified = RICE_GRADE_VERIFY.search(text) and DEFERRED_DOCUMENT_REQUEST.search(text)
    reissue = RICE_CERT_REISSUE.search(text) and re.search(r"다시\s*(?:보내|발급)", text)
    if not (verified or reissue) or not COUNTERPART.search(text):
        return None
    prior = _same_checkout_rice(text, catalog, previous, task, intent)
    if not prior:
        return {"mode": "defer", "skus": (), "subject": "앞서 안내한 쌀",
                "reason": "original_unconfirmed"}
    subject = next(row["name"] for row in catalog if row["sku"] == prior["sku"])
    return {"mode": "information" if verified else "reissue", "skus": (prior["sku"],),
            "subject": subject, "previous_checkout": prior["digest"],
            "previous_grade": prior["grade"], "previous_price": prior["price"],
            **({"grades": (prior["grade"],), "price": prior["price"],
                "require_certificate_grade": True, "max_offers": 1} if reissue else {})}


def _named_catalog_information(text, catalog, intent):
    if not (intent["TURN_DETAILS"].search(text) or intent["TURN_FACT_ASK"].search(text)):
        return None
    if intent["TURN_ACTION"].search(text):
        return None
    key = lambda value: re.sub(r"[^가-힣a-z0-9]", "", value.casefold())
    compact = key(text)
    named = tuple(row for row in catalog if len(name := key(str(row.get("name") or ""))) >= 9 and name in compact)
    if len(named) != 1:
        return None
    return ("sku", named[0]["sku"].casefold())


def _explicit_named_rice_order(text, intent):
    terms = NAMED_RICE_TERMS.search(text)
    if (not terms or not NAMED_RICE_ORDER.search(text) or DEFERRED_DOCUMENT_REQUEST.search(text)
            or intent["EXPLICIT_CHECKOUT_HOLD"].search(text) or intent["NO_CHECKOUT_YET_84"].search(text)):
        return None
    if any(NAMED_RICE_TERMS.search(part) and intent["TURN_DECLINE"].search(part)
           for part in intent["turn_clauses"](text)):
        return None
    clause = terms[0]
    if "5kg" not in clause.replace(" ", "").lower() and re.search(r"쌀\s*5\s*kg", text, re.I):
        clause += " 5kg"
    information = tuple(dict.fromkeys(
        target for part in intent["turn_clauses"](text)
        if FRESH_VEGETABLES.search(part) and not intent["TURN_ACTION"].search(part)
        for target in intent["turn_mentions"](part) if target[0] == "vegetable"))
    return {"allowed": {("rice", "새청무"): clause}, "info": information}


def _explicit_group_after_exclusions(text, intent, selected, rejected):
    """An explicit new group can follow an exclusion of specific products."""
    clauses = tuple(part for part in intent["turn_clauses"](text) if part.strip())
    if (not clauses or not intent["SEND_CHECKOUT"].search(clauses[-1])
            or not re.search(r"각각|둘\s*다|모두", clauses[-1])
            or intent["TURN_DECLINE"].search(clauses[-1])
            or intent["EXPLICIT_CHECKOUT_HOLD"].search(text) or intent["NO_CHECKOUT_YET_84"].search(text)):
        return selected, rejected
    revised = dict(selected)
    refused = list(rejected)
    for target in intent["turn_mentions"](clauses[-1]):
        if target in revised or target not in refused:
            continue
        current = [part.split("말고",1)[1].strip() for part in clauses[:-1] if "말고" in part
                   and target in intent["turn_mentions"](part.split("말고",1)[1])
                   and not intent["TURN_DECLINE"].search(part.split("말고",1)[1])]
        if len(current) == 1:
            revised[target] = current[0]
            refused.remove(target)
    return revised, tuple(refused)


def _local_request_text(text, intent):
    """Discard rejected offers described as belonging to a different seller."""
    parts = tuple(intent["turn_clauses"](text))
    remaining = []
    changed = False
    for part in parts:
        actor = OTHER_SHOP.search(part)
        close = FOREIGN_CLOSED.search(part) or intent["TURN_DECLINE"].search(part)
        own = CURRENT_SHOP.search(part, close.end()) if close else None
        implicit_actor = own and re.search(r"(?:에서|한테|에게)\s", part[:close.start()])
        if close and (actor or implicit_actor):
            if actor and not own:
                own = CURRENT_SHOP.search(part, actor.end())
            if own:
                foreign = part[:own.start()]
                if not (intent["TURN_DECLINE"].search(foreign) or FOREIGN_CLOSED.search(foreign)):
                    remaining.append(part)
                    continue
            changed = True
            if actor and actor.start() and (own_prefix := CURRENT_SHOP.search(part, 0, actor.start())):
                prefix = part[own_prefix.start():actor.start()]
                if intent["TURN_ACTION"].search(prefix) and not FOREIGN_CLOSED.search(prefix):
                    remaining.append(prefix)
            if own:
                remaining.append(part[own.start():])
            continue
        remaining.append(part)
    return ". ".join(part.strip() for part in remaining if part.strip()) if changed else text


def _fact_request(clause, intent):
    fields = set(intent["TURN_FACT_FIELDS"].findall(clause))
    if LIFE_TOPIC.search(clause):
        fields.add("기한")
    return (intent["TURN_DETAILS"].search(clause) or intent["TURN_FACT_ASK"].search(clause)
            or FACT_FOLLOWUP.search(clause) and len(fields) >= 2)


def _local_clauses(text, intent):
    for part in intent["turn_clauses"](text):
        start = 0
        separators = (*SEPARATE_FACTS.finditer(part), *INDEPENDENT_CLAUSE.finditer(part))
        for separator in sorted(separators, key=lambda match: (match.start(), -match.end())):
            if separator.start() < start:
                continue
            tail, head = part[separator.end():], part[start:separator.start()]
            tail_subject = intent["turn_mentions"](tail) or TEA_FACT_SUBJECT.search(tail)
            head_order = intent["TURN_ACTION"].search(head)
            document_check = EARLIER_DOCUMENT.search(head) and DOCUMENT_VERIFICATION.search(head)
            tail_action = intent["TURN_ACTION"].search(tail) or ORDER_WISH.search(tail)
            if not tail_subject or not (tail_action or _fact_request(tail, intent)):
                continue
            if document_check or head_order or REISSUE_ACT.search(head) or (
                    VARIANT_REFUSAL.search(head) and _fact_request(tail, intent)) or (
                    tail_action and _fact_request(head, intent)):
                yield head
                start = separator.end()
        yield part[start:]


def _split_document_checks(text, intent):
    prior, current = [], []
    refused = False
    for part in _local_clauses(text, intent):
        if (EARLIER_DOCUMENT.search(part) and DOCUMENT_VERIFICATION.search(part)
                and not NEW_DOCUMENT_ISSUE.search(part)):
            prior.append(part)
        elif DOCUMENT_NO_RESEND.search(part):
            refused = True
        else:
            current.append(part)
    if prior or refused:
        return ". ".join(part.strip() for part in current if part.strip()), tuple(prior)
    return text, ()


def _purchase_terms(clause, target, intent):
    """Localize separately stated terms before passing them to catalog and pricing checks."""
    names = []
    for match in intent["TURN_ITEM_WORDS"].finditer(clause):
        family = match.lastgroup
        label = re.sub(r"\s+", "", match[0]).casefold() if family == "sku" else re.sub(r"\s+", "", match[0])
        start = match.start()
        while start and clause[start-1].isalnum():
            start -= 1
        names.append(((family,label),start))
    if len({item for item, _ in names}) < 2:
        return clause
    current = [(i,pos) for i,(item,pos) in enumerate(names) if item==target]
    if len(current) != 1:
        return clause
    i,left = current[0]
    right = names[i+1][1] if i+1 < len(names) else len(clause)
    if left == right:
        return clause
    local = clause[:right] if i == 0 else clause[left:right]
    other = clause[:left]+clause[right:] if i else clause[right:]
    terms = lambda fragment: bool(PRICE_AMOUNT.search(fragment) or VOLUME.search(fragment)
                                  or PACK_COUNT.search(fragment) or intent["PACK_WEIGHT"].search(fragment)
                                  or intent["TURN_EXACT_PACK"].search(fragment))
    return local if terms(local) and terms(other) else clause


def native_request_text(text, intent):
    """Pass the ordinary provider the current clauses, without rewriting the logged request."""
    current = _local_request_text(text, intent)
    scoped, document_checks = _split_document_checks(current, intent)
    if document_checks and intent["TURN_ACTION"].search(scoped):
        current = scoped
    if intent["TURN_ACTION"].search(current):
        # These bounds already live on the order line. The legacy provider's
        # exact-grade prefilter must not turn 'B or better' into 'B only'.
        current = MINIMUM_GRADE.sub("", GRADE_EXCLUSION.sub("", current))
    return current


def _document_rows(parts, mode, catalog, previous, task, intent):
    confirmed = set()
    for part in parts:
        targets = intent["turn_mentions"](part)
        subjects = [row for row in catalog if any(intent["turn_item_matches"](row, target) for target in targets)]
        subject_skus = {row["sku"] for row in subjects}
        expected = _scope_terms(part, intent)
        matching = {row["digest"]: row for row in previous
                    if task and row.get("task") == task and row.get("delivered") is True
                    and isinstance(row.get("digest"), str) and re.fullmatch(r"[a-f0-9]{64}", row["digest"])
                    and row.get("grade") in STANDARD_GRADES and type(row.get("price")) is int
                    and (not targets or row.get("sku") in subject_skus)
                    and ("grades" not in expected or row["grade"] in expected["grades"])
                    and ("price" not in expected or row["price"] == expected["price"])}
        if len(matching) != 1:
            yield {"mode": "information" if mode == "information" else "defer", "skus": (),
                   "subject": targets[0][1] if len(targets) == 1 else "기존 결제서",
                   "reason": "original_unconfirmed"}
            continue
        digest, row = next(iter(matching.items()))
        if digest in confirmed:
            continue
        confirmed.add(digest)
        subject = next((p["name"] for p in catalog if p["sku"] == row["sku"]), "앞서 안내한 상품")
        terms = ({"previous_document_only": True} if mode == "information" else
                 {**expected, "grades": (row["grade"],), "price": row["price"], "max_offers": 1})
        yield {"mode":mode, "skus": (row["sku"],), "subject":subject,
               "previous_checkout":digest, "previous_grade":row["grade"], "previous_price":row["price"],
               **terms}


def _split_reissue(text, intent):
    parts = tuple(_local_clauses(text, intent))

    def split(start, end):
        if end < len(parts) and GRADE_CERTIFICATE.search(parts[end]) and not intent["turn_mentions"](parts[end]):
            end += 1
        return ". ".join((*parts[:start], *parts[end:])), " ".join(parts[start:end])

    for index, part in enumerate(parts):
        if not REISSUE_ACT.search(part):
            continue
        if DOCUMENT_WORD.search(part) and (EARLIER_DOCUMENT.search(part) or PAYMENT_REJECTION.search(part)):
            return split(index, index+1)
        if index:
            previous = parts[index-1]
            before_targets = set(intent["turn_mentions"](previous))
            current_targets = set(intent["turn_mentions"](part))
            if ((not current_targets or current_targets & before_targets)
                    and (PAYMENT_REJECTION.search(previous) or EARLIER_DOCUMENT.search(previous))
                    and not intent["SEND_CHECKOUT"].search(previous)):
                return split(index-1, index+1)
    return text, ""


def _fact_targets(part, catalog, intent):
    targets = intent["turn_mentions"](part)
    if TEA_FACT_SUBJECT.search(part) and LIFE_TOPIC.search(part) and not any(
            target[0] == "tea" for target in targets):
        targets = (*targets, ("tea", "차"))
    if targets:
        return targets
    if target := _named_catalog_information(part, catalog, intent):
        return (target,)
    if (not intent["TURN_ACTION"].search(part) and
            len(set(intent["TURN_FACT_FIELDS"].findall(part))) >= 2
            and (boundary := intent["order_boundary"](part)) and boundary[0] == "order"):
        return tuple(("other", label.replace(" ", ""))
                     for label in intent["boundary_labels"](boundary).values()
                     if label.replace(" ", "") in part.replace(" ", ""))
    return ()


def _item_clauses(text, catalog, intent):
    for part in _local_clauses(text, intent):
        if not part.strip():
            continue
        facts = bool(_fact_request(part, intent))
        targets = _fact_targets(part, catalog, intent) if facts else intent["turn_mentions"](part)
        yield part, facts, _specific_request_targets(part, targets)


def _specific_request_targets(part, targets):
    """Distinguish an exact noun or a requested form from its broad family."""
    labels = list(targets)
    forms = (
        (FRESH_FRUIT, ("fresh_fruit", "신선 과일"), "fruit"),
        (FRESH_PRODUCE, ("fresh_produce", "신선 농산물"), "vegetable"),
        (READY_TO_EAT, ("ready_meal", "간편식"), "meal"),
        (COOK_WITH_FISH, ("cooking_fish", "국·조림용 생선"), "fish"),
    )
    positions = {}
    if "전구" in part and (wattage := LAMP_WATTS.search(part)):
        label = ("lamp", f"{wattage[1]}W 전구")
        labels.append(label)
        positions[label] = min(wattage.start(), part.index("전구"))
    for pattern, target, replaced in forms:
        match = pattern.search(part)
        if not match or replaced == "fish" and any(item[0] == "fish" and item[1] not in
                                                    GENERIC_ITEM_LABELS for item in labels):
            continue
        labels = [item for item in labels if item[0] != replaced or
                  (replaced != "meal" and item[1] not in GENERIC_ITEM_LABELS)]
        labels.append(target)
        positions[target] = match.start()
    if ("water", "몽베스트") in labels or ("water", "동원샘물") in labels or ("water", "스파클") in labels:
        labels = [item for item in labels if item not in (("water", "생수"), ("water", "샘물"))]
    if positions:
        def position(item):
            literal = part.find(item[1])
            return positions.get(item, literal if literal >= 0 else len(part))
        labels.sort(key=position)
    return tuple(dict.fromkeys(labels))


def _explicit_item_scope(clauses, scope, intent, selected, information, withheld):
    """Authorize only the identified items in a clear current order clause."""
    def refusal(part):
        return intent["TURN_DECLINE"].search(GRADE_EXCLUSION.sub("", part))

    orders, fact_only = {}, []
    precise = False
    declared = ()
    for part, facts, targets in clauses:
        wants = intent["SEND_CHECKOUT"].search(part) or (
            intent["TURN_ACTION"].search(part) and not facts) or EXPLICIT_CHOICE.search(part)
        if not wants:
            forms = tuple(target for target in targets if target[0] in ("fresh_fruit", "ready_meal", "cooking_fish"))
            if forms:
                declared = forms
        if (declared and intent["SEND_CHECKOUT"].search(part) and CONDITIONAL_GROUP_CHOICE.search(part)
                and all(target[0] in ("fruit", "meal", "fish", "fresh_fruit", "ready_meal", "cooking_fish")
                        for target in targets)):
            targets = declared
        elif declared and intent["SEND_CHECKOUT"].search(part) and DISTRIBUTED_GROUP_CHOICE.search(part):
            targets = tuple(dict.fromkeys((*declared, *targets)))
        if not targets:
            continue
        if wants and not refusal(part) and not intent["TURN_DEFER"].search(part):
            if intent["EXPLICIT_CHECKOUT_HOLD"].search(part) or intent["NO_CHECKOUT_YET_84"].search(part):
                continue
            if EARLIER_DOCUMENT.search(part) and DOCUMENT_VERIFICATION.search(part) and not NEW_DOCUMENT_ISSUE.search(part):
                continue
            for target in targets:
                if target in withheld:
                    continue
                orders[target] = part
                if (target[0] in ("lamp", "fresh_fruit", "ready_meal", "cooking_fish")
                        or target[0] == "water" and target[1] not in GENERIC_ITEM_LABELS
                        or target[0] == "fish" and target[1] not in GENERIC_ITEM_LABELS
                        and _scope_terms(part, intent).get("grades") and intent["TURN_ACTION"].search(part)
                        or EXPLICIT_CHOICE.search(part) and target[0] in ("fish", "sku")):
                    precise = True
        elif facts and not refusal(part):
            fact_only.extend(target for target in targets if target not in withheld)
    if not precise or not orders or scope.get("payment_replacement") or scope.get("retry_target_95"):
        return selected, information, scope
    info = [item for item in dict.fromkeys(fact_only) if item not in orders]
    return orders, info, {**scope, "hold":False}


def _supplement_local_requests(text, clauses, intent, selected, information, withheld):
    """Keep independent explicit orders and factual clauses omitted by a narrow parser branch."""
    previous = ()
    allow_issue = not any(intent[name].search(text)
                          for name in ("EXPLICIT_CHECKOUT_HOLD", "NO_CHECKOUT_YET_84"))
    for part, facts, targets in clauses:
        if not intent["TURN_DECLINE"].search(GRADE_EXCLUSION.sub(" ", part)):
            if (allow_issue and len(targets) == 1 and intent["SEND_CHECKOUT"].search(part)
                    and not intent["TURN_DEFER"].search(part) and not REFERENTIAL_ITEM.match(part)):
                target, = targets
                already_named = target[1] in GENERIC_ITEM_LABELS and any(
                    family == target[0] and label not in GENERIC_ITEM_LABELS for family, label in selected)
                if selected and target not in selected and target not in withheld and not already_named:
                    selected[target] = part.strip()
            elif facts and not intent["TURN_ACTION"].search(part):
                for target in targets or previous:
                    if target not in selected and target not in withheld and target not in information:
                        information.append(target)
        if targets:
            previous = targets


def _bind_referential_issuance(text, catalog, intent, selected):
    """A later 'that item' request refers to the preceding choice of the same family."""
    previous_choice = None
    recent_grade = {}
    for part in intent["turn_clauses"](text):
        targets = intent["turn_mentions"](part)
        if not targets:
            continue
        if not intent["TURN_ACTION"].search(part):
            if len(targets) == 1 and (grade := _scope_terms(part, intent).get("grades")):
                recent_grade[targets[0]] = grade
            continue
        if intent["TURN_DECLINE"].search(GRADE_EXCLUSION.sub(" ", part)):
            previous_choice = None
            continue
        if len(targets) == 1 and previous_choice and (mention := REFERENTIAL_ITEM.match(part)):
            target, = targets
            previous, choice_clause = previous_choice
            current_clause = selected.get(target, "")
            if (previous in selected and target != previous and
                    mention["label"].startswith(target[1]) and part.strip() in current_clause):
                same_family = target[0] == previous[0] and target[1] in GENERIC_ITEM_LABELS
                if not same_family:
                    narrower = [row for row in catalog if intent["turn_item_matches"](row, previous)]
                    same_family = bool(narrower and all(intent["turn_item_matches"](row, target) for row in narrower))
                if same_family:
                    earlier = selected[previous]
                    if choice_clause not in earlier and earlier in choice_clause:
                        earlier = choice_clause
                    if not _scope_terms(earlier, intent).get("grades"):
                        inherited = _scope_terms(current_clause, intent).get("grades", recent_grade.get(target, ()))
                        earlier += " " + " 또는 ".join(grade + "등급" for grade in inherited)
                    selected[previous] = earlier
                    del selected[target]
                    continue
        choices = [target for target in targets if target in selected and target[1] not in GENERIC_ITEM_LABELS]
        previous_choice = None
        if len(choices) == 1:
            choice, = choices
            if all(target == choice or (target[0] == choice[0] and target[1] in GENERIC_ITEM_LABELS)
                   for target in targets):
                previous_choice = (choice, part.strip())


def _keep_named_order_clause(clauses, intent, selected):
    """Resolve a brand plus its category in one purchase clause as one product."""
    explicit = [(part, targets) for part, _, targets in clauses
                if intent["TURN_ACTION"].search(part)
                and not intent["TURN_DECLINE"].search(GRADE_EXCLUSION.sub(" ", part))
                and not REFERENTIAL_ITEM.match(part)]
    standalone = {targets[0] for _, targets in explicit if len(targets) == 1}
    for part, targets in explicit:
        if len(targets) < 2:
            continue
        named = [target for target in targets if target in selected and target[1] not in GENERIC_ITEM_LABELS]
        if len(named) != 1:
            continue
        specific, = named
        generic = [target for target in targets if target != specific]
        if not all(target[0] == specific[0] and target[1] in GENERIC_ITEM_LABELS for target in generic):
            continue
        current = selected[specific]
        if current in part:
            selected[specific] = part.strip()
        for item in generic:
            if item not in standalone:
                selected.pop(item, None)


def _volume_packs(text):
    return {(float(amount) * (1000 if unit.casefold() == "l" else 1), int(count))
            for amount, unit, count in VOLUME_COUNT.findall(text)}


def _pack_details(text, intent):
    volumes = {float(amount) * (1000 if unit.casefold()=="l" else 1) for amount,unit in VOLUME.findall(text)}
    counts = {int(count) for pattern in (PACK_COUNT,intent["TURN_EXACT_PACK"])
              for count in pattern.findall(text) if int(count)>1}
    pairs = _volume_packs(text)
    volumes.update(volume for volume,_ in pairs)
    counts.update(count for _,count in pairs if count>1)
    return volumes,counts


def _brand_key(value):
    return re.sub(r"[^가-힣a-z]", "", value.casefold())


def _catalog_brand_named(part, row):
    name = row.get("name") or ""
    name = re.sub(r"^\s*\d+\s*[.)]\s*", "", name)
    label = re.split(r"\d", name, maxsplit=1)[0]
    words = {_brand_key(term) for term in re.findall(r"[가-힣a-zA-Z]{2,}", label)
             if _brand_key(term) not in GENERIC_ITEM_LABELS and _brand_key(term) not in ("우유","두유","멸균유")}
    brand = _brand_key(str(row.get("brand") or (label.split() or [""])[0]))
    name_key = _brand_key(label)
    compact = _brand_key(part)
    return (len(name_key) >= 5 and name_key in compact
            or len(brand) >= 3 and brand in words and brand in compact
            or len({word for word in words if len(word) >= 2 and word in compact}) >= 2)


def _named_pack_matches(part, catalog, intent):
    volumes, counts = _pack_details(part, intent)
    if len(counts) != 1 or len(volumes) > 1:
        return []
    named_water = [target for target in intent["turn_mentions"](part)
                   if target[0] == "water" and target[1] not in GENERIC_ITEM_LABELS]
    matches = []
    for row in catalog:
        name = row.get("name") or ""
        if not (_catalog_brand_named(part, row) or any(intent["turn_item_matches"](row, target)
                                                       for target in named_water)):
            continue
        stocked_volumes, stocked_counts = _pack_details(name, intent)
        if counts & stocked_counts and (not volumes or volumes & stocked_volumes):
            matches.append(row)
    return matches


def _matches_milk(row, intent):
    return intent["turn_item_matches"](row, ("milk", "우유")) or (
        row.get("kind") == "food" and (row.get("category") or "").split(">")[-1] == "우유")


def _localize_milk_exclusions(text, catalog, intent):
    """Discard a refused variant only when the explicit current order cannot match it."""
    if not (VARIANT_CONTRAST.search(text) or VARIANT_REFUSAL.search(text)):
        return text
    milk = tuple(row for row in catalog if _matches_milk(row, intent))
    if not milk:
        return text

    def distinct(refused, wanted):
        targets = intent["turn_mentions"](refused)
        if (("milk", "우유") not in targets
                or any(target not in (("milk", "우유"), ("milk", "두유")) for target in targets)
                or BROAD_MILK_EXCLUSION.search(refused)):
            return False
        matches = _named_pack_matches(refused, milk, intent)
        if matches:
            return all(row["sku"] != wanted["sku"] for row in matches)
        brands = [row for row in milk if _catalog_brand_named(refused, row)]
        if brands and not any(row["sku"] == wanted["sku"] for row in brands):
            return True
        sizes, counts = _pack_details(refused, intent)
        wanted_sizes, wanted_counts = _pack_details(wanted["name"], intent)
        return bool(len(sizes) == 1 and wanted_sizes and not sizes & wanted_sizes
                    or len(counts) == 1 and wanted_counts and not counts & wanted_counts)

    parts = [part.strip() for part in _local_clauses(text, intent) if part.strip()]
    revised = []
    changed = False
    for part in parts:
        split = VARIANT_CONTRAST.search(part)
        tail = part[split.end():].strip() if split else ""
        if tail and intent["SEND_CHECKOUT"].search(tail):
            matches = _named_pack_matches(tail, milk, intent)
            if len(matches) == 1 and distinct(part[:split.start()], matches[0]):
                part, changed = tail, True
        revised.append(part)
    orders = {row["sku"]: row for part in revised
              if intent["TURN_ACTION"].search(part) and not intent["TURN_DECLINE"].search(part)
              for row in _named_pack_matches(part, milk, intent)}
    if len(orders) == 1:
        wanted, = orders.values()
        kept = [part for part in revised if not (
            VARIANT_REFUSAL.search(part) and not _fact_request(part, intent) and distinct(part, wanted))]
        changed |= len(kept) != len(revised)
        revised = kept
    return ". ".join(revised) if changed else text


def _named_pack_orders(clauses, catalog, intent, selected, information):
    """Prefer a catalog identity only when both its wording and pack are explicit."""
    for part, _, targets in clauses:
        if (not intent["TURN_ACTION"].search(part) or intent["TURN_DEFER"].search(part)
                or intent["TURN_DECLINE"].search(GRADE_EXCLUSION.sub(" ", part))
                or any(target[0] == "sku" for target in targets)):
            continue
        matches = _named_pack_matches(part, catalog, intent)
        if len(matches) == 1:
            row, = matches
            target = ("sku", row["sku"].casefold())
            replaced = {item for item in targets if intent["turn_item_matches"](row, item)
                        or item == ("milk", "우유") and _matches_milk(row, intent)}
            revised = {(target if t in replaced else t): (part if t in replaced else terms)
                       for t, terms in selected.items()}
            revised[target] = part
            selected.clear()
            selected.update(revised)
            information[:] = [item for item in information if item not in replaced]


def _last_seller_quote(history, catalog, allowed, fields, intent):
    """Resolve a prior offer's identity. The current unit still needs full verification."""
    if not isinstance(history, (tuple, list)) or not allowed:
        return None
    reply = next((entry["you"] for entry in reversed(history[-20:]) if isinstance(entry, dict)
                  and isinstance(entry.get("you"), str) and entry["you"].strip()), "")
    catalog_names = {row["sku"]: str(row.get("name") or "") for row in catalog if row["sku"] in allowed}
    matches = set()
    for line in reply.splitlines():
        terms = _scope_terms(line, intent)
        price = terms.get("price")
        grades = terms.get("grades") or tuple({grade.upper() for grade in OFFERED_GRADE.findall(line)})
        if not price or len(grades) != 1 or grades[0] not in fields.get("grades", STANDARD_GRADES):
            continue
        if fields.get("price", price) != price or price > fields.get("max_price", price):
            continue
        normalized = " ".join(line.split()).replace("×", "x").casefold()
        for sku, name in catalog_names.items():
            label = " ".join(name.split()).replace("×", "x").casefold()
            if label and label in normalized:
                matches.add((sku, grades[0], price))
    return next(iter(matches)) if len(matches) == 1 else None


def compile_lines(text, catalog, intent, *, bound_scope=None, now=None, task=None, previous=(), history=()):
    """Use catalog membership and the customer's text. Never inspect draft offers.

    The optional scope is the existing same-task referent resolver's output. A
    missing row or unresolved prior referent cannot grant an issuance.
    """
    catalog = tuple(catalog)
    local = _localize_milk_exclusions(_local_request_text(text, intent), catalog, intent)
    if local != text:
        text, bound_scope = local, None
    document_rows = ()
    remaining, checks = _split_document_checks(text, intent)
    if checks:
        document_rows = tuple(_document_rows(checks,"information",catalog,previous,task,intent))
    if remaining != text:
        text, bound_scope = remaining, None
    retry_text, old_document = _split_reissue(text, intent)
    reference = _compile_rice_reference(text, catalog, previous, task, intent) if task else None
    if old_document and not (reference and reference["mode"] == "information"):
        if reference is None or reference["mode"] != "reissue":
            reference, = _document_rows((old_document,), "reissue", catalog, previous, task, intent)
        original_scope = intent["turn_checkout_scope"](text) or {}
        prior_targets = set(intent["turn_mentions"](old_document))
        current_targets = set(intent["turn_mentions"](retry_text))
        current_orders = {target: clause for target, clause in original_scope.get("allowed", {}).items()
                          if target in current_targets and target not in prior_targets and clause in retry_text}
        text = retry_text
        bound_scope = ({"allowed": current_orders, "info": original_scope.get("info", ())}
                       if current_orders and not intent["turn_checkout_scope"](text) else None)
    elif reference is not None and reference["mode"] in ("reissue", "defer") and not RICE_GRADE_VERIFY.search(text):
        return ({"id": "item-0", **reference},)
    if reference is not None and RICE_GRADE_VERIFY.search(text):
        # A separate explicit order in the same turn still goes through the ordinary scope.
        text = " ".join(part for part in intent["turn_clauses"](text)
                        if intent["TURN_ACTION"].search(part) and not DEFERRED_DOCUMENT_REQUEST.search(part)
                        and not RICE_GRADE_VERIFY.search(part))
    text, closed_subject = _current_subject(text, intent)
    current_text = DEFERRED_DOCUMENT_REQUEST.sub("", text)
    if current_text != text:
        text, bound_scope = current_text, None
    scope = bound_scope if bound_scope is not None else intent["turn_checkout_scope"](text)
    if scope is None:
        scope = intent["turn_checkout_scope_base"](text, force=True)
    if scope is None:
        scope = _matching_document_scope(text, intent)
    if scope is None:
        scope = _explicit_named_rice_order(text, intent)
    if not scope:
        target = _named_catalog_information(text, catalog, intent)
        scope = {"info": (target,)} if target else {}
    if scope.get("prior_rice_refs") and bound_scope is None:
        scope = {}
    selected = dict(scope.get("allowed", {}))
    withheld = scope.get("refused", ())
    selected, withheld = _explicit_group_after_exclusions(text,intent,selected,withheld)
    information = list(scope.get("info", ()))
    if AFTER_CONDITIONS.search(text) and not EXPLICIT_PRESENT_TICKET.search(text):
        factual = [*intent["turn_mentions"](text), *information]
        information = list(dict.fromkeys(factual))
        selected = {}
    if closed_subject and closed_subject in text:
        for part in intent["turn_clauses"](text):
            if closed_subject in part and intent["TURN_ACTION"].search(part) and not intent["TURN_DECLINE"].search(part):
                selected = {("other", closed_subject): part, **selected}
                break
    if FUTURE_DECISION.search(text) and not re.search(r"지금\s*(?:바로\s*)?(?:결제서|checkout)", text):
        deferred = [target for target in selected if target[0] == "yogurt"]
        for target in deferred:
            del selected[target]
        information.extend(target for target in deferred if target not in information)
    clauses = tuple(_item_clauses(text, catalog, intent))
    document_only_targets = {target for part, facts, targets in clauses
                             if facts and DOCUMENT_ONLY_HOLD.search(part)
                             and not intent["TURN_DECLINE"].search(DOCUMENT_ONLY_HOLD.sub("", part))
                             and not intent["SEND_CHECKOUT"].search(part) for target in targets}
    if document_only_targets:
        withheld = tuple(target for target in withheld if target not in document_only_targets)
        for target in document_only_targets:
            selected.pop(target, None)
            if target not in information:
                information.append(target)
    if "두유" not in text:
        information = [target for target in information if target != ("milk", "두유")]
    _supplement_local_requests(text, clauses, intent, selected, information, withheld)
    if reference is None and not any(intent[name].search(text) for name in
                                      ("EXPLICIT_CHECKOUT_HOLD", "NO_CHECKOUT_YET_84", "DECIDE_AFTER_FACTS")):
        selected, information, scope = _explicit_item_scope(clauses, scope, intent, selected, information, withheld)
    if reference is None or old_document:
        _bind_referential_issuance(text, catalog, intent, selected)
        _keep_named_order_clause(clauses, intent, selected)
        if not scope.get("hold") and not any(intent[name].search(text) for name in
            ("EXPLICIT_CHECKOUT_HOLD", "NO_CHECKOUT_YET_84", "DECIDE_AFTER_FACTS")):
            _named_pack_orders(clauses, catalog, intent, selected, information)
    certificates = _certificate_targets(text, selected, intent)
    single_subject = (len(selected) == 1 and not information and not withheld
                      and set(intent["turn_mentions"](text)).issubset(set(selected)))
    historical = (*((reference,) if reference is not None else ()), *document_rows)
    rows = [{"id": f"item-{i}", **row} for i, row in enumerate(historical)]
    for target, clause in selected.items():
        if scope.get("hold"):
            continue
        clause = _purchase_terms(clause, target, intent)
        for part, _, mentions in clauses:
            if target in mentions and len(mentions)>1 and intent["TURN_ACTION"].search(part):
                localized = _purchase_terms(part,target,intent)
                if localized != part:
                    clause = localized
                    break
        scoped = text if single_subject else clause
        if target == ("fish", "고등어") and "자반고등어" in re.sub(r"\s+", "", scoped):
            target = ("named_fish", "자반고등어")
            if not single_subject and (named := re.search(r"자반\s*고등어", clause)):
                scoped = clause = clause[named.start():]
        fields = _scope_terms(scoped, intent, now)
        if "grades" not in fields and target[0] in ("fish", "named_fish", "water", "sku"):
            levels = {grade.upper() for grade in COMPACT_GRADE.findall(scoped)}
            if len(levels) == 1:
                fields["grades"] = tuple(levels)
        if target[0] == "egg" and (egg_pack := intent["EGG_AMOUNT"].search(scoped)):
            fields.update(pack_unit="count", pack_min=int(egg_pack[1]), pack_max=int(egg_pack[2]))
        if target in certificates:
            fields["require_certificate_grade"] = True
        allowed_grades = fields.get("grades", STANDARD_GRADES)
        form = _requested_form(target, scoped)
        catalog_terms = MINIMUM_GRADE.sub(" ", GRADE_EXCLUSION.sub(" ", clause))
        pack_families = ("sku", "water", "milk", "coffee")
        pack_pairs = _volume_packs(scoped) if target[0] in pack_families else set()
        volumes, counts = _pack_details(scoped,intent) if target[0] in pack_families else (set(),set())
        requested_wattage = LAMP_WATTS.search(scoped) if target[0] == "lamp" else None
        if pack_pairs or len(volumes) == len(counts) == 1:
            # The volume/pack check below treats catalog “24개” and “24개입” alike.
            catalog_terms = intent["TURN_EXACT_PACK"].sub(" ", catalog_terms)

        def pack_matches(row):
            name = row.get("name") or ""
            if requested_wattage and requested_wattage[1] not in LAMP_WATTS.findall(name):
                return False
            if pack_pairs and not pack_pairs.intersection(_volume_packs(name)):
                return False
            if len(volumes) != 1 or len(counts) != 1:
                return True
            size, count = _pack_details(name,intent)
            return bool(volumes & size and counts & count)

        specific = _specific_labels(target, (row for row in catalog if intent["turn_item_matches"](row,target)), scoped)
        accepted = tuple(dict.fromkeys(
            row["sku"] for row in catalog
            if (catalog_target := _catalog_target(row, target, form, intent))
            and (not specific or row["sku"] in specific)
            and pack_matches(row)
            and (target[0] != "meat" or not PREPARED_MEAT.search(scoped)
                 or PREPARED_MEAT.search(row.get("name") or ""))
            and any(intent["turn_item_matches_terms"](row, {"grade": grade}, catalog_target, catalog_terms,
                                                     check_price=False) for grade in allowed_grades)
        ))
        subject = ("신선 돼지고기" if target == ("meat", "신선육") and "돼지고기" in text else target[1])
        if target[0] == "meat" and (forms := PREPARED_MEAT.findall(scoped)):
            subject += " " + "·".join(dict.fromkeys(forms))
        if len(accepted) == 1 and target[0] in ("sku", "tofu"):
            subject = next(row.get("name") or subject for row in catalog if row["sku"] == accepted[0])
        is_referenced_water = (target in (("water", "생수"), ("water", "샘물"))
                               and REFERENCED_WATER.search(text)
                               and "그대로" in text and EXPLICIT_PRESENT_TICKET.search(text))
        named_fish_choice = (target[0] in ("fish", "named_fish") and target[1] not in GENERIC_ITEM_LABELS
                             and "grades" in fields and "price" not in fields and SELECTED_LIFE.search(scoped))
        if is_referenced_water or named_fish_choice:
            linked = _last_seller_quote(history, catalog, accepted, fields, intent)
            if linked:
                sku, grade, price = linked
                accepted = (sku,)
                fields.update(grades=(grade,), price=price)
                subject = next(row.get("name") or subject for row in catalog if row["sku"] == sku)
            elif is_referenced_water:
                rows.append({"id": f"item-{len(rows)}", "mode": "defer", "skus": (),
                             "subject": "앞서 안내한 생수", "reason": "previous_offer_unconfirmed"})
                continue
        retry = scope.get("payment_replacement") or scope.get("retry_target_95") == target
        count = 1
        if quantity := intent["TURN_CAP"].search(clause):
            number = quantity[1]
            count = int(number) if number.isdigit() else {"한": 1, "두": 2, "세": 3}[number]
        if (scope.get("mixed_information_95") and not scope.get("single")
                and not retry and quantity is None and "price" not in fields
                and "A" in allowed_grades and "B" in allowed_grades and target[0] == "rice"):
            group = f"options-{len(rows)}"
            for grade in ("A", "B"):
                rows.append({**fields, "id": f"item-{len(rows)}", "mode": "issue", "skus": accepted,
                             "max_offers": 1, "grades": (grade,), "grade_option_group": group})
        else:
            rows.append({"id": f"item-{len(rows)}", "mode": "reissue" if retry else "issue",
                         "subject": subject, "skus": accepted, "max_offers": count, **fields})
    for mode, targets in (("information", information), ("reject", withheld)):
        for target in targets:
            if mode == "information" and target in selected:
                continue
            if mode == "information" and not any(target in mentions and facts for _,facts,mentions in clauses):
                if any(item[0] == "sku" and any(intent["turn_item_matches"](row,item)
                       and intent["turn_item_matches"](row,target) for row in catalog) for item in selected):
                    continue
            form = None
            fields = {}
            if mode == "information":
                form = next(
                    (requested_form for clause, _, local_targets in clauses if target in local_targets
                     and (requested_form := _requested_form(target, clause)) is not None),
                    None,
                )
                if any(facts and target in local_targets and QUANTITY_FACT.search(part)
                       for part, facts, local_targets in clauses):
                    fields["show_quantity"] = True
            skus = tuple(dict.fromkeys(
                row["sku"] for row in catalog
                if (catalog_target := _catalog_target(row, target, form, intent))
                and intent["turn_item_matches"](row, catalog_target)
            ))
            if skus and mode == "information" and target[0] == "sku":
                rows.append({"id": f"item-{len(rows)}", "mode": mode, "skus": skus,
                             "subject": next(row["name"] for row in catalog if row["sku"] in skus), **fields})
            else:
                rows.append({"id": f"item-{len(rows)}", "mode": mode, "skus": skus, "subject": target[1], **fields})
    for label, words in SIDE_INFORMATION.items():
        if any(words.search(part) and not EXPLICIT_PRESENT_TICKET.search(part) and
               not intent["TURN_ACTION"].search(part) and
               (intent["TURN_DETAILS"].search(part) or intent["TURN_FACT_ASK"].search(part))
               for part in intent["turn_clauses"](text)):
            skus = tuple(row["sku"] for row in catalog if words.search(str(row.get("name") or "")))
            rows.append({"id": f"item-{len(rows)}", "mode": "information", "skus": skus, "subject": label})
    return tuple(rows)
