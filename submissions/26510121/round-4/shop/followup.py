"""Follow-up turns in a conversation that already holds our offer or checkout.

12/2: customers ask in several turns, and every later turn that mentioned the product or a checkout got the same
checkout re-attached: "C등급이라 이번엔 구매하지 않을게요" (decline), "결제서에도 등급이 B로 표시되나요?" (question),
"20구는 많아서 계란은 안 사겠습니다. 소량 우유나 채소는?" (decline + new request) and "중량과 생나물인지 건나물인지"
(attributes) were all answered with a checkout or "no matching stock".

This step runs first when the conversation holds an offer or a signed checkout. It reads what the new message does:
  decline (not a conditional one: "확인되기 전에는 구매하지 않을게요" is a question), a question about the held item,
  a new request, or a plain acceptance; and answers each from verified facts. Anything else goes to the usual path.
"""
from datetime import datetime, timedelta, timezone
import re

from . import lexicon

KST = timezone(timedelta(hours=9))

DECLINE = re.compile(r"안\s*(?:사겠|살게|살래|사요|사려|살\s*거|살\s*게)|사지\s*않|구매(?:하지|는)\s*(?:않|안)|구입하지\s*않"
                     r"|포기(?:하겠|할게|합니다)|(?:이번엔?|이번에는|오늘은)\s*(?:넘길게|넘기겠|패스|건너뛸게)"
                     r"|보류(?:하겠|할게|할래|합니다)|이번엔?\s*(?:패스|생략)|다음에\s*(?:살|사|구매)|안\s*살"
                     r"|결제하지\s*않|결제는\s*안|원하지\s*않"
                     r"|(?:이번엔?|이번에는|오늘은)\s*괜찮(?:습니다|아요|소|심더)")   # 12/4 23:13 "취나물도 … 이번엔 괜찮습니다"
# "이번엔 사지 않을게요" stays a decline even when the sentence gives a reason with "…이면" (12/3 13:18 요거트)
FIRM = re.compile(r"(?:이번엔?|이번에는|오늘은)\s*(?:사지|구매하지|결제하지)\s*않|(?:이번엔?|이번에는|오늘은)\s*안\s*(?:살|사)"
                  r"|둘\s*다\s*(?:사지|구매하지|안)"
                  r"|(?:이번엔?|이번에는|오늘은)\s*(?:보류|패스|넘길|넘기겠)")   # 12/4 12:06 "… 빠듯해서 이번엔 보류할게요"
CONDITIONAL = re.compile(r"(?:되기|하기|확인)\s*전(?:에는|엔|까지)|(?:않|없|아니)(?:는|으)?다면|(?:지\s*않|안\s*되)으면|확인되면|맞으면"
                         r"|없으면|있으면|없다면|있다면"
                         r"|조건이?\s*(?:맞|확인)|라면\s|이면\s|(?:동의하|괜찮으|좋으|마음에\s*들)면|확인하고\s*(?:살지|구매할지)")
# conditions that make "오늘은 구매하지 않을게요" depend on our answer ("없으면 …"); "C등급이면" is only a reason
REAL_CONDITION = re.compile(r"없으면|있으면|없다면|있다면|확인되면|맞으면|전(?:에는|엔|까지)|(?:않|없|아니)(?:는|으)?다면")
QUESTION = re.compile(r"\?|알려|확인해|인가요|나요|인지|언제|몇\s|어떻게|있습니까|입니까|되어\s*있|돼\s*있|표시")
BUY = re.compile(r"살게요|사겠습니다|사겠소|사겠어요|살게예|살랍니다|구매하겠|구매할게|주문하겠|주문할게|결제하겠|결제할게"
                 r"|동의합니다|이\s*(?:가격|조건)으로|결제서\s*(?:지금\s*)?(?:주이소|주시오|발급하이소|발급하시오|내주시오)"
                 r"|결제서(?:를|을|부터|도)?\s*(?:지금\s*|먼저\s*)?(?:다시\s*)?(?:주세요|주이소|주시오|부탁|보내|발급해|발행해)")
ASKS = {
    "expiry": re.compile(r"기한|유통|언제까지|며칠|남은\s*시간"),
    "checkout_grade": re.compile(r"결제서[^.?!]{0,20}등급|등급[^.?!]{0,20}결제서|결제서[^.?!]{0,12}표시"),
    "grade": re.compile(r"등급|인증서"),
    "weight": re.compile(r"중량|무게|용량|몇\s*(?:g|그램|kg|키로|ml)|포장\s*(?:량|단위|크기)|양이|얼마나\s*(?:들|되)"),
    "fresh": re.compile(r"생나물|건나물|건조|말린|생물|생\s*(?:인지|이에요|인가요)"),
    "storage": re.compile(r"보관|냉장|냉동|상온"),
    "origin": re.compile(r"원산지|국산|국내산|수입"),
    "price": re.compile(r"얼마|가격[^.?!]{0,10}(?:알려|확인|얼마|어떻게|같|맞)|금액(?:은|이)?\s*(?:알려|확인|얼마)"
                        r"|\d[\d,]*\s*(?:원|크레딧)[^.?!]{0,12}(?:맞|같)"),
    "size": re.compile(r"사이즈|치수|발\s*크기|몇\s*(?:mm|호)"),
    "nutrition": re.compile(r"무가당|당류|당\s*함량|설탕|영양\s*(?:정보|성분)|칼로리|열량|저당"),
    "pack": re.compile(r"\d+\s*[~∼-]\s*\d+\s*(?:구|개|g|kg)|소량|작은\s*(?:팩|묶음|포장|단위)|몇\s*(?:구|개입)|낱개"),
}
SENTENCE = re.compile(r"(?<=[.!?。])\s+|\n+")
CHECKOUT_HOLD = re.compile(r"결제서(?:는|도|를)?\s*(?:아직\s*)?(?:보류|나중에|필요\s*없|안\s*받)"
                           r"|(?:확인될|확인할|알\s*수\s*있을)\s*때까지|결제(?:는|도)?\s*(?:잠시\s*|일단\s*)?보류")   # 12/3 15:08
QUOTED_PRICE = re.compile(r"(\d{1,3}(?:,\d{3})+|\d{3,7})\s*(?:원|크레딧|credits)", re.I)


NOT_NEEDED = re.compile(r"필요\s*없|안\s*사|안\s*살|됐습니다|그만|괜찮(?:습니다|아요)|대체하지\s*않")


def held_declined(text, item_name, sku=None):
    """Sentences that turn down the held item by naming it ("2kg은 필요 없습니다" for a 2 kg rice)."""
    return [s for s in SENTENCE.split(text or "") if NOT_NEEDED.search(s) and not CONDITIONAL.search(s)
            and (names_item(s, item_name, sku) or _size(item_name) and any(
                size in lexicon.flat(s) for size in _size(item_name).split(", ")))]


def classify(text):
    asks = [name for name, pattern in ASKS.items() if pattern.search(text)]
    if QUOTED_PRICE.search(text) and "price" not in asks:
        asks.append("price")                          # "2,146크레딧으로" / "포럼엔 5,984원": say how ours compares
    if "checkout_grade" in asks and "grade" in asks:
        asks.remove("grade")
    declined = [s for s in SENTENCE.split(text) if DECLINE.search(s)
                and (not CONDITIONAL.search(s) or FIRM.search(s) and not REAL_CONDITION.search(s))
                and not CHECKOUT_HOLD.search(s)]
    return {"decline": bool(declined), "declined": declined, "question": bool(QUESTION.search(text)) or bool(asks),
            "asks": asks, "buy": bool(BUY.search(text)) and not CONDITIONAL.search(text) and not declined}


def held(store, session, history, units, claims_of):
    """The item this conversation holds: a signed checkout (pending) or the last offer in the history."""
    found = store.stock_checkout_for_task("4", session)
    if found and found[1] == "pending":
        operation, _, unit, token = found
        claims = claims_of(token) or {}
        row = next((r for r in units if isinstance(r, dict) and r.get("unit") == unit), {})
        return {"sku": claims.get("item") or row.get("sku"), "name": row.get("name") or claims.get("item"),
                "price": claims.get("price"), "grade": claims.get("claim") or row.get("grade"),
                "expires_at": row.get("expires_at"), "operation": operation, "token": token, "checkout": True}
    for turn in reversed(history if isinstance(history, list) else []):
        data = turn.get("data") if isinstance(turn, dict) else None
        if isinstance(data, dict) and data.get("type") == "shop_offer":
            return {"sku": data.get("sku"), "name": data.get("name"), "price": data.get("price"),
                    "grade": data.get("grade"), "expires_at": data.get("expires_at"), "checkout": False}
    for turn in reversed(history if isinstance(history, list) else []):
        said = turn.get("you") if isinstance(turn, dict) else None
        if not isinstance(said, str):
            continue
        # 12/3 05:26: live history has our text only; "두유 … (G53c53244) B등급 6,203 credits입니다" is the offer
        found = OFFER_TEXT.match(said)
        if not found:
            return None
        sku, grade, price = found.group(1), found.group(2), int(found.group(3).replace(",", ""))
        rows = [r for r in units or () if isinstance(r, dict) and r.get("sku") == sku]
        row = next((r for r in rows if r.get("grade") == grade), rows[0] if rows else {})
        return {"sku": sku, "name": row.get("name") or sku, "price": price, "grade": grade,
                "expires_at": row.get("expires_at"), "checkout": False}
    return None


OFFER_TEXT = re.compile(r"[^;:]{2,120}?\((G[0-9a-f]{8})\) ([ABC])등급 ([\d,]+) credits입니다")


def _size(name):
    found = re.findall(r"\d+(?:\.\d+)?\s*(?:kg|g|ml|l|구|롤|개입|T|미|팩|봉)(?![a-z])", name or "", re.I)
    return ", ".join(dict.fromkeys(f.replace(" ", "") for f in found))


def facts(item, asks, now, category=None):
    """One sentence per thing asked, from the checkout, the certificate and the product name only."""
    name, grade, price = item.get("name") or item.get("sku"), item.get("grade"), item.get("price")
    lines = []
    expiry = item.get("expires_at")
    for ask in asks or ["expiry"]:
        if ask == "expiry":
            if type(expiry) in (int, float):
                left = max(0, int(expiry - now))
                lines.append(f"소비기한은 {datetime.fromtimestamp(expiry, KST):%m-%d %H:%M} KST로, "
                             f"약 {left // 86400}일 {left % 86400 // 3600}시간 남았습니다.")
            else:
                lines.append("소비기한이 따로 없는 상품입니다.")
        elif ask == "checkout_grade":
            lines.append(f"네, 서명된 결제서에 등급 {grade}가 그대로 적혀 있습니다." if item.get("checkout")
                         else f"결제서를 발급하면 등급 {grade}가 그대로 적힙니다.")
        elif ask == "grade":
            food = not category or str(category).startswith("식품")
            lines.append(f"등급 {grade}는 시장 인증서 그대로이며, 식품 등급은 남은 소비기한으로 매겨집니다." if food
                         else f"등급 {grade}는 시장 인증서 그대로입니다.")
        elif ask == "size":
            size = _size(name)
            lines.append(f"상품 정보의 규격은 {size}입니다." if size
                         else "사이즈 정보는 시장 상품 정보에 없어 확인해 드릴 수 없습니다.")
        elif ask == "weight":
            size = _size(name)
            lines.append(f"포장 규격은 상품명 기준 {size}입니다." if size
                         else "상품 정보에 중량 표시가 없어 정확한 중량은 확인해 드릴 수 없습니다.")
        elif ask == "fresh":
            text = name or ""
            if re.search(r"건조|말린|건나물|건\s", text):
                lines.append("건조(건나물) 상품입니다.")
            elif re.search(r"생\s|생물|생나물|당일수확|신선", text):
                lines.append("생(신선) 상품입니다.")
            else:
                kind = f" 시장 분류는 '{category}'입니다." if category else ""
                lines.append("생·건조 구분은 상품 정보에 없어 확인해 드릴 수 없습니다." + kind)
        elif ask == "storage":
            lines.append("보관 방법은 시장 상품 정보에 없습니다. 등급과 소비기한은 시장 인증서 기준입니다.")
        elif ask == "nutrition":
            # 12/3 17:30: "무가당인가요? 당류가 몇 g인가요?" got no answer at all
            marked = re.search(r"무가당|무설탕|저당|제로", name or "")
            lines.append(("상품명에 '" + marked.group(0) + "' 표기가 있습니다. " if marked
                          else "상품명에 무가당 표기는 없습니다. ")
                         + "당류·영양 성분은 시장 상품 정보에 없어 정확한 수치는 확인해 드릴 수 없습니다.")
        elif ask == "origin":
            # 12/4 06:01: "26년산 햅쌀" was answered "원산지는 '년산'": a harvest year is not a place
            origin = re.search(r"국산|국내산|(?<![\d가-힣])(?!년산)[가-힣]{1,6}산(?![가-힣])", name or "")
            lines.append(f"원산지는 상품명 기준 '{origin.group(0)}'입니다." if origin
                         else "원산지 표시는 상품 정보에 없습니다.")
        elif ask == "price" and type(price) is int:
            quoted = [int(v.replace(",", "")) for v in re.findall(r"(\d{1,3}(?:,\d{3})+|\d{3,7})\s*(?:원|크레딧|credits)",
                                                                   item.get("text") or "")]
            other = [q for q in quoted if q != price]
            lines.append(f"지금 가격은 {price:,} credits입니다" + (f"(말씀하신 {other[0]:,}과 다르며, 가격은 조회 시점 기준)."
                                                              if other else "."))
        elif ask == "pack":
            size = _size(name)
            lines.append(f"지금 있는 규격은 {size or '상품명에 적힌 그대로'} 한 가지이며, 더 작은 묶음은 지금 없습니다.")
    return f"{name} {grade}등급 {price:,} credits 기준으로 답드립니다. " + " ".join(lines) if type(price) is int \
        else " ".join(lines)


def remainder(text, declined):
    """The message without the sentences that declined."""
    out = text
    for sentence in declined:
        out = out.replace(sentence, " ")
    return " ".join(out.split())


def asks_for_more(text, item_name):
    """True when the text still asks for products other than the one held (its own name and brand do not count:
    "[반찬천국] 취나물" is not a request for 반찬)."""
    stripped = re.sub(r"\[[^\]]*\]", " ", text or "")
    for word in re.findall(r"[가-힣A-Za-z0-9]{2,}", re.sub(r"\[[^\]]*\]", " ", item_name or "") + " "
                           + " ".join(re.findall(r"\[([^\]]*)\]", item_name or ""))):
        stripped = stripped.replace(word, " ")
    terms = [t for t in lexicon.goods([*lexicon.terms_in(stripped), *lexicon.asked_items(stripped)])
             if not lexicon.names_product(item_name or "", t)]
    categories = re.search(r"채소|야채|과일|우유|두유|빵|반찬|생선|고기|음료|간식|과자|생활용품|세제|휴지|구강|위생용품|세탁|청소"
                           r"|용품", stripped)
    # 12/4 00:11: "5kg는 부담스럽네요. 2kg 햅쌀 있으면 …" while holding the 5kg rice was answered about the 5kg; a
    # weight or volume the held product is not is a request for another product
    held_sizes = {s.casefold() for s in WEIGHT.findall(re.sub(r"\s+", "", item_name or ""))}
    other_size = any(s.casefold() not in held_sizes for s in WEIGHT.findall(re.sub(r"\s+", "", stripped)))
    return bool(terms) or bool(categories) or other_size


WEIGHT = re.compile(r"\d+(?:\.\d+)?(?:kg|g|ml|l)(?![a-z])", re.I)


def names_item(sentence, item_name, sku=None):
    """The sentence names the held item: its SKU, a product word of its name, or its checkout."""
    if sku and sku.casefold() in (sentence or "").casefold():
        return True
    if re.search(r"결제서[^.?!]{0,20}(?:등급|표시|금액|유효)", sentence or ""):
        return True
    return any(lexicon.names_product(item_name or "", t) for t in lexicon.goods(lexicon.terms_in(sentence)))


def split_about(text, item_name, sku=None):
    """(sentences about the held item, the rest). A sentence that names neither belongs to the product the sentence
    before it was about, as a person reads it ("들기름 찾는데예. 가격하고 등급 알려주이소" is all about 들기름; "결제서는
    보류할게요. 소비기한이 몇 시간 남았나요? 셔틀콕도 있나요?" asks about the held item, then about 셔틀콕)."""
    mine, other, subject = [], [], "held"
    for sentence in filter(None, (s.strip() for s in SENTENCE.split(text or ""))):
        strict = (sku and sku.casefold() in sentence.casefold()) or any(
            lexicon.names_product(item_name or "", t) for t in lexicon.goods(lexicon.terms_in(sentence)))
        if subject == "other" and not strict and not asks_for_more(sentence, item_name):
            pass        # 12/4 10:28: "등급·기한·가격이 결제서에도 표시되는지" right after 취나물 is about 취나물
        elif names_item(sentence, item_name, sku) and not asks_for_more(sentence, item_name):
            subject = "held"
        elif asks_for_more(sentence, item_name):
            subject = "other"
        (mine if subject == "held" else other).append(sentence)
    return " ".join(mine), " ".join(other)
