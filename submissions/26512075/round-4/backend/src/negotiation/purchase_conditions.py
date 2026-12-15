"""Recognize verifiable one-unit quote terms. Final approval stays with the buyer."""
import re
from datetime import datetime, timedelta, timezone

EXPIRY = re.compile(r"기한|만료|남은\s*(?:기간|시간)|(?:유효|유통|보관)\s*기간|언제까지")
GRADE = re.compile(r"(?<![a-zA-Z])([ABC])\s*등급", re.I)
DURATION = re.compile(r"(최소\s*)?(\d+)\s*(일|시간)\s*(이상|초과|이하|미만|이내|넘게|남)?")
PRICE = re.compile(r"((?:최대|예산(?:은|이)?)\s*)?(\d[\d,]*)\s*(?:크레딧|credits?|원)\s*(이하|미만|이내|이상|초과|까지)?", re.I)
SKU = re.compile(r"(?<![a-zA-Z0-9])G[0-9a-f]{8}(?![a-zA-Z0-9])", re.I)
SIZE = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|ml|g|l)(?![a-z])", re.I)
# Only confirm predicates whose subject and comparison can be checked from a market unit.
PREDICATE = re.compile(r"(?:이?라면|다면|[으이]?면|이고|이며)(?=\s|[,.!?？]|$)")
VERIFIABLE = re.compile(
    r"(?:[ABC]\s*등급|재고(?:가|는)?\s*(?:있|충분하)|"
    r"(?:기한|기간|가격|조건)(?:이|가|은|는)?\s*(?:괜찮|맞|충분하|넉넉하)|"
    r"(?:일|시간|원|크레딧|credits?)\s*(?:이상|이하|미만|초과|이내|까지|넘게)(?:\s*남(?:았)?)?|"
    r"(?:일|시간)\s*남(?:았)?|등급\s*재고(?:가)?\s*있|[1한]\s*(?:개|포)\s*있)$", re.I)
KST = timezone(timedelta(hours=9))

ONE_UNIT = re.compile(
    r"(?P<item>[\w.:-]+(?:\s+[\w.:-]+){0,12}?)\s+"
    r"(?:하나|(?:1|한)\s*(?:포|개|팩|병|봉|세트))(?:를|만)?\s*"
    r"(?:요|(?:사려고요|사려구요|살게요|주세요|구매할게요)"
    r"(?:[.,! ]+얼마(?:예요|에요|인가요))?)?[.?!？~ ]*", re.I)
NAMED_DAYS = {"하루": "1일", "이틀": "2일", "사흘": "3일", "일주일": "7일"}


def selected_item(text):
    match = ONE_UNIT.fullmatch(text.strip())
    if not match or re.search(r"입고|견적|매입|포럼|게시|예약|취소|말고|대신|이면|으면|다면|라면", match["item"]):
        return None
    return match["item"]


def selection_matches(item, sku, name):
    # Require every named detail. An unknown variant or second item needs clarification.
    token = r"[\w:-]+(?:\.[\w:-]+)*"
    words = re.findall(token, GRADE.sub("", item).casefold())
    catalog = set(re.findall(token, name.casefold())) | {sku.casefold()}
    return bool(words) and all(word in catalog for word in words)


def numeric_days(text):
    return re.sub(r"하루|이틀|사흘|일주일", lambda m: NAMED_DAYS[m[0]], text)


def conditional_inquiry(text):
    intent = re.search(r"결제서|구매|살게|살께|사겠|살래", text)
    predicate = re.search(r"기한|기간|남은|이하|미만|이상|이내|예산|최대|최소|재고|다면|라면|이면|으면|배송|보증|환불|보장", text)
    return bool(intent and (predicate or EXPIRY.search(text)))


def refers_to_offer(text):
    """Only inherit the SKU for an explicitly referential or condition-only follow-up."""
    terms = (
        r"(?:이|그|해당)\s*(?:상품|제품|제안|조건)|[ABC]\s*등급|[0-9,.!?？\s]+|"
        r"남은|유통기한|소비기한|기한|기간|시간|일|재고|가격|상품가|예산|최소|최대|크레딧|credits?|원|"
        r"이상|이하|미만|초과|이내|넘게|괜찮|있|남|맞|으로|라면|다면|으면|이면|면|"
        r"았|한\s*(?:포|개|팩|병|봉|세트)|살게요|하고|결제서|구매|발급|진행|부탁|해요|해|주세요|합니다|이|가|에|은|는|도|을|를|로|고")
    return not re.sub(terms, "", numeric_days(text), flags=re.I)


def read_conditions(text):
    """Return a clarification instead of treating an unsupported bound as satisfied."""
    text = numeric_days(text)
    if (len(text) > 2000 or re.search(r"(?<![\w-])[-−]\s*\d|\d\.\d+\s*(?:일|시간|원|크레딧|credits?|개|포)", text, re.I)
            or re.search(r"취소|말고|대신|않으면|아니면|또는|혹은|배송|도착|보증|반품|환불|무상|무료|미개봉|정품|무결점|성분|할인|총액|수수료|안\s*(?:살|사|할)|(?:구매|결제)\s*안|않겠", text)):
        return None, "요청하신 조건을 모두 확인할 수 없습니다. 원하는 상품·등급·상품 가격 상한·최소 남은 기한을 알려 주세요."
    counts = re.findall(r"(\d+|한|두|세|네|여러)\s*(?:포|개|팩|병|봉|세트)(?!장|월)", text)
    if any(n not in ("1", "한") for n in counts):
        return None, "결제서는 실제 재고 1개 단위로 발급합니다. 1개 구매를 원하시면 다시 요청해 주세요."
    if any(not VERIFIABLE.search(text[:m.start()].rstrip()) for m in PREDICATE.finditer(text)):
        return None, "조건을 재고 정보와 대조할 수 없습니다. 원하는 등급·상품 가격 상한·최소 남은 기한을 알려 주세요."
    grades = {g.upper() for g in GRADE.findall(text)}
    if len(grades) > 1 or re.search(r"[ABC]\s*등급\s*(?:이상|이하|보다)", text, re.I):
        return None, "원하는 등급 한 가지를 지정해 주세요."
    amounts = [m for m in PRICE.finditer(text) if m[1] or m[3]]
    durations = list(DURATION.finditer(text))
    max_price = None
    if amounts:
        if len(amounts) != 1 or amounts[0][3] in ("이상", "초과"):
            return None, "상품 가격 상한을 ‘2,000 credits 이하’처럼 알려 주세요."
        m = amounts[0]
        if not re.fullmatch(r"\d{1,9}|\d{1,3}(?:,\d{3}){1,2}", m[2]):
            return None, "상품 가격 상한을 정수로 알려 주세요."
        max_price = int(m[2].replace(",", "")) - int(m[3] == "미만")
    elif re.search(r"예산|가격\s*상한|(?:원|크레딧|credits?)\s*(?:보다|이하|미만)|\d\s*만\s*원", text, re.I):
        return None, "상품 가격 상한을 숫자와 단위로 알려 주세요. 예: 2,000 credits 이하."
    min_seconds = 0
    if durations:
        if len(durations) != 1 or not (durations[0][1] or durations[0][4]) or durations[0][4] in ("이하", "미만", "이내"):
            return None, "최소 남은 기한을 ‘3일 이상’ 또는 ‘12시간 이상’처럼 알려 주세요."
        m = durations[0]
        min_seconds = int(m[2]) * (86400 if m[3] == "일" else 3600) + int(m[4] in ("초과", "넘게"))
    elif re.search(r"\d+\s*(?:일|시간|주|개월|달)|하루|이틀|사흘|일주일", text):
        return None, "최소 남은 기한을 ‘3일 이상’ 또는 ‘12시간 이상’처럼 알려 주세요."
    wants_expiry = bool(EXPIRY.search(text) or durations)
    if not (wants_expiry or max_price is not None or grades or "재고" in text or "가격" in text):
        return None, "확인하려는 조건을 알려 주세요. 현재 재고의 등급, 상품 가격, 남은 기한을 확인할 수 있습니다."
    return dict(grade=next(iter(grades), None), max_price=max_price,
                min_seconds=min_seconds, wants_expiry=wants_expiry), None


def matching_skus(text, units):
    """Only match names and sizes against this shop's verified inventory."""
    named = {u["sku"]: u.get("name") or u["sku"] for u in units.values()}
    explicit = {code.lower() for code in SKU.findall(text)}
    ids = {word.strip(".:").lower() for word in re.findall(r"[A-Za-z0-9_.:-]+", text)}
    known_ids = ids.intersection(sku.lower() for sku in named)
    sizes = {n + unit.lower() for n, unit in SIZE.findall(text)}
    matches = {}
    for sku, name in named.items():
        product_sizes = {n + unit.lower() for n, unit in SIZE.findall(name)}
        if sizes and not sizes <= product_sizes:
            continue
        if explicit or known_ids:
            if sku.lower() in (explicit or known_ids):
                matches[sku] = name
        elif any(re.search(re.escape(word) + r"(?:은|는|이|가|을|를|으로|로|의|\s|[,.!?]|$)", text, re.I)
                 for word in re.findall(r"[가-힣]+|[a-zA-Z]{2,}", name) if word.lower() not in ("kg", "ml", "등급", "sku")):
            matches[sku] = name
    if len(explicit | known_ids) > 1:
        return {}
    return matches


def expiry_limit(unit_expiry, conditions):
    if unit_expiry is None:
        return None
    return unit_expiry - (conditions or {}).get("min_seconds", 0)


def matches_unit(unit, price, conditions, now):
    if not conditions:
        return True
    expiry = unit["expires_at"]
    if conditions["grade"] and unit.get("grade") != conditions["grade"]:
        return False
    if conditions["wants_expiry"] and expiry is None:
        return False
    promised = conditions.get("unit_expires_at")
    if promised is not None and (expiry is None or expiry < promised):
        return False
    limit = expiry_limit(expiry, conditions)
    return ((limit is None or limit > now) and
            (conditions["max_price"] is None or price <= conditions["max_price"]))


def confirmed_terms(conditions):
    if not conditions:
        return ""
    parts = []
    if conditions["max_price"] is not None:
        parts.append(f"상품가 {conditions['max_price']:,} credits 이하")
    if conditions["min_seconds"]:
        seconds = conditions["min_seconds"]
        amount, unit = ((seconds // 86400, "일") if seconds % 86400 == 0 else
                        (seconds // 3600, "시간") if seconds % 3600 == 0 else (seconds, "초"))
        parts.append(f"남은 기한 최소 {amount}{unit}")
    if conditions.get("unit_expires_at") is not None:
        end = datetime.fromtimestamp(conditions["unit_expires_at"], KST)
        parts.append(end.strftime("상품 만료 %Y-%m-%d %H:%M KST"))
    return "".join(" | " + part for part in parts)
