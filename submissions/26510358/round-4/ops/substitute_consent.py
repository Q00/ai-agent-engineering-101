"""Bind a single-item request and a later substitute choice to the shop's existing handler."""
import re
from datetime import datetime, timedelta, timezone

from pack_demand import MISS_WORDS, REJECT, SIZE, item_phrases, pack_fits, word_matches


GRADE = re.compile(r"(?<![a-z])([ABC])\s*등급", re.I)
QUOTE = re.compile(r"^(?P<name>.+?) / (?P<grade>[ABC])등급 / (?P<price>\d+) credits / 소비기한 "
                   r"(?P<expiry>\d{4}-\d\d-\d\d \d\d:\d\d KST|표시 없음)[^\n]*? / 보증 (?P<warranty>\d+)시간[^\n]*$", re.M)
QUOTE_ONLY = " 결제서는 보내지 마세요."
NO_ALTERNATIVE = re.compile(r"말고|사[지진]\s*않|안\s*(?:살|사겠|삽)|필요\s*없|보류|거절|없으면\s*없다고|대체품.{0,8}(?:제외|싫|사양)")
ACCEPT = re.compile(r"살게|사겠|구매(?:하겠|할게|하겠습니다)|(?:결제서|checkout).{0,18}(?:주세요|부탁|보내)|"
                    r"(?:그걸|그것|그거|그\s*(?:조건|상품|제품))로\s*(?:주세요|부탁|진행)|(?:선택|주문)(?:합니다|할게|하겠)", re.I)
REFERENCE = re.compile(r"제안|대체|대안|그걸|그것|그거|(?:안내한|말씀하신|그)\s*(?:상품|제품|조건)")
SINGLE_ACCEPT = re.compile(r"\s*(?:네|예|좋아요|좋습니다)[\s,.!]*(?:주세요|구매할게요|구매하겠습니다|살게요|주문할게요)[\s.!]*")
GENERIC = {"상등급", "상품", "포장", "묶음", "단품", "소포장", "대용량", "등급", "국산", "단일품종", "kg", "ml"}
EXCLUDED_GOOD = re.compile("(" + "|".join(map(re.escape, sorted(MISS_WORDS, key=len, reverse=True))) +
                           r")(?:은|는|을|를)?\s*(?:빼고|대신|제외하고)")


def pack_request(text):
    # "쌀 한 개 결제서" is purchase quantity; "한 팩만", "낱개" still specify a package.
    return re.sub(r"\s+한\s*(?:개|팩)(?:으로|을)?(?=\s|[.!?]|$)", "", text)


def order_quantity(text):
    """Read '5kg 1개 살게요' as one 5kg item. Never relax '1개입', '1개짜리' or a multiplier."""
    return re.sub(r"(\d+(?:\.\d+)?\s*(?:kg|ml|g|l|구|티백|t)(?:\s*[ABC]\s*등급)?\s+)1\s*개"
                  r"(?=\s+(?:살게|사겠|구매|주문|결제서|주세요|부탁|수수료\s*(?:포함|까지)|총(?:액|\s*\d)))",
                  r"\1한 개", text, flags=re.I)


def information_only(text):
    """Do not grant signing scope for a question about an item's terms alone."""
    # A buyer can retract an earlier request in the same message. Do this
    # before looking for a positive checkout verb in the earlier clause.
    if re.search(r"(?:구매|주문|결제(?:서(?:\s*발급)?)?)(?:은|는|을|를)?\s*(?:(?:일단|우선|지금은|아직|잠시)\s*)*"
                 r"(?:보류(?!하지\s*마)|하지\s*않(?:겠|습|아))", text):
        return True
    if re.search(r"(?:결제서|checkout)(?:는|를)?\s*(?:보내|발급하)지\s*마", text, re.I):
        return True
    if ACCEPT.search(text) or re.search(r"재발급|다시\s*보내|결제서.{0,20}(?:발급|부탁|요청)|"
                                        r"(?:사고|구매하고)\s*싶|(?:개|팩|병|구|kg|등급|쌀|김치)\s*주세요", text, re.I):
        return False
    return bool(re.search(r"얼마|가격|금액|총액|재고|있나요|소비기한|유통기한|남은\s*기한", text)
                and re.search(r"[?？]|알려|궁금|문의|있나요|인가요|얼마예요|있을까요|확인해|확인\s*부탁", text))


def standard_total(price):
    """The ordinary Market buyer fee. A network fee change can alter the final amount."""
    return price + price // 100 + 210


def total_budget(text):
    """Only a limit explicitly on the total, distinct from a stated shelf price."""
    if not re.search(r"수수료\s*(?:를\s*)?(?:포함|까지)|총(?:액|합|금액|비용|결제|\s*\d)|"
                     r"최종\s*(?:금액|결제|가격)|합계", text):
        return None
    amounts = re.findall(r"(\d[\d,]*)\s*(?:credits?|크레딧|원)\s*(미만|보다\s*적)?", text, re.I)
    if not amounts:
        return None
    # One checkout cannot enforce a limit on a basket or resolve conflicting prices.
    if (len(amounts) != 1 or len(item_phrases(text, MISS_WORDS)) > 1
            or re.search(r"(?:[2-9]|\d{2,}|두|세|네|여러)\s*(?:개|팩|봉|상자|묶음)(?!입)", text)):
        return 0
    number, strict = amounts[0]
    raw = number.replace(",", "")
    return int(raw) - bool(strict) if len(raw) <= 12 else 0


def under_budget(shelf, terms, cap):
    """Narrow the signer's existing selection to exact prices, preserving prior expiry and warranty."""
    affordable = {(i["sku"], i["grade"], i["price"]) for i in shelf
                  if i.get("sku") and i.get("grade") and type(i.get("price")) is int
                  and 0 < i["price"] and standard_total(i["price"]) <= cap}
    if terms is None:
        return sorted(affordable)
    return [(sku, grade, price, *prior) for sku, grade, price in sorted(affordable)
            for s, g, p, *prior in terms if (s, g) == (sku, grade) and p in (None, price)]


def add_estimate(result, shelf, cap):
    """Use just one quote confirmed by the handler and catalog. Never change a signed offer."""
    reply = result.get("reply") or ""
    data = result.get("data") or {}
    if (result.get("ok") is False or data.get("checkouts") or data.get("checkout_jwt")
            or data.get("receipt") or data.get("sig_seller") or re.search(r"총액|수수료|품절", reply)):
        return
    quotes = list(QUOTE.finditer(reply))
    if len(quotes) != 1:
        return
    row = quotes[0]
    if len(row["price"]) > 12:
        return
    price = int(row["price"])
    listed = [i for i in shelf if (i.get("name"), i.get("grade")) == (row["name"], row["grade"])
              and type(i.get("price")) is int and i["price"] > 0]
    if not price or len(listed) != 1:
        return
    regular = listed[0]["price"]
    if price != regular:
        # The handler may cap a returning buyer's saving at the cost floor. Verify its exact amount.
        saving = re.findall(r"단골 5% 할인\(-(\d{1,12})원\)", row[0])
        # Older receipts name the cap without printing a saving. Require the exact published floor.
        floor = listed[0].get("floor_price")
        capped = ("재방문 5% 할인 적용(하한 적용 시 조정)." in row[0] and not saving
                  and type(floor) is int and price == max(floor, regular * 95 // 100))
        if not (regular * 95 // 100 <= price < regular and (saving == [str(regular - price)] or capped)):
            return
    total = standard_total(price)
    note = f"1개 일반 결제 기준 상품가 {price} credits / 구매자 수수료 {total-price} credits / 예상 총액 {total} credits."
    if cap and total > cap:
        note += " 요청하신 총액을 넘어서 예약하지 않았습니다."
    result["reply"] = reply + "\n" + note


def varieties(word, phrase, family):
    tokens = {t for name in family for t in re.findall(r"[가-힣A-Za-z]{2,}", name.lower())}
    labels = {t for t in tokens - GENERIC - {word} if t in phrase.lower() and
            any(t not in n.lower() for n in family) and not REJECT.match(phrase.lower().partition(t)[2])}
    # A variety can be new to both the shelf and the forecast (e.g. "백진주 쌀").
    # Preserve a leading, unrecognised product modifier on an explicitly restricted request.
    prefix = re.search(r"(?:^|\s)([가-힣A-Za-z]{2,})\s+" + re.escape(word), phrase, re.I)
    if prefix and re.search(r"만|그대로|결제서|checkout|살게|구매|사겠", phrase, re.I):
        token = prefix[1].lower()
        if (token not in tokens | GENERIC | {"혹시", "현재", "오늘", "이번", "지금", "일반", "다시", "지난번", "혹시나", "말고", "대신"}
                and not token.endswith(("는", "던", "을", "한", "할", "용", "도", "에", "로", "면", "서", "요"))):
            labels.add(token)
    return labels


def permitted(terms, sku, grade, price, expiry=None, warranty=None):
    """The same constraint applies to new signatures and replayed checkout envelopes."""
    for s, g, p, *quoted in terms:
        if (sku, grade) != (s, g) or p is not None and price != p:
            continue
        if not quoted:
            return True
        try:
            minute = int(float(expiry)) // 60 if expiry else None
        except (TypeError, ValueError, OverflowError):
            return False
        if quoted == [minute, warranty]:
            return True
    return False


def quote_minute(match):
    if match["expiry"] == "표시 없음":
        return None
    expiry = datetime.strptime(match["expiry"], "%Y-%m-%d %H:%M KST").replace(tzinfo=timezone(timedelta(hours=9)))
    return int(expiry.timestamp()) // 60


def accepted_quote(text, last, shelf):
    """Resolve a price-only acceptance of the immediately preceding unsigned, single quote."""
    data = last.get("data")
    if (last.get("role") != "assistant" or not isinstance(data, dict) or data.get("checkouts") != []
            or data.get("checkout_jwt") or data.get("receipt") or last.get("substitute")):
        return
    if not isinstance(last.get("text"), str) or not re.search(r"살게요|구매할게요|사겠습니다", text):
        return
    quotes = list(QUOTE.finditer(last["text"]))
    if len(quotes) != 1:
        return
    row = quotes[0]
    if len(row["price"]) > 12 or len(row["warranty"]) > 5:
        return
    price = int(row["price"])
    grade = row["grade"]
    # Accept the stated item price, optionally with a reiteration of the same grade and price.
    # Do not consume unparsed conditions, size changes, multiple items, or a withheld decision.
    amount = rf"(?:{price}|{price:,})\s*(?:원|크레딧|credits?)"
    label = rf"{grade}\s*등급"
    # A commercial label may coexist with one official grade. Only allow a description of confusion.
    descriptor = rf"(?:상등급|특등급|상품명|표기|표시|{label})"
    clarification = (rf"(?:다만\s*)?(?:{descriptor}[에의과와이가]?\s*){{1,5}}"
                     r"(?:(?:함께|같이)\s*있어서?\s*)?(?:헷갈립니다|헷갈려요|혼란스럽습니다)[.!]\s*")
    detail = rf"(?:(?:공식\s*)?등급은\s*{label}\s*[,·]?\s*가격은\s*{amount}(?:이라고|으로)?\s*(?:명확히\s*)?(?:적어서|표시해서)?\s*)?"
    request = rf"결제서[에를]?\s*{detail}(?:발급해\s*주세요|보내\s*주세요|주세요|부탁드립니다)[.!]?\s*"
    if not re.fullmatch(rf"\s*(?:그럼|그러면|네)?[,\s]*{amount}(?:으로|에)\s*(?:살게요|구매할게요|사겠습니다)[.!]?\s*"
                        rf"(?:{clarification})?(?:{request})?(?:확인하고\s*결제하겠습니다[.!]?)?\s*", text, re.I):
        return
    skus = {r["sku"] for r in shelf if r.get("sku") and (r.get("name"), r.get("grade")) == (row["name"], grade)}
    if len(skus) == 1:
        try:
            minute = quote_minute(row)
        except ValueError:
            return
        return row["name"], [(skus.pop(), grade, price, minute, int(row["warranty"]))]


def smaller_pack(text, last, shelf):
    if not re.search(r"(?:더\s*)?작은\s*(?:포장|규격|팩)|더\s*적은\s*(?:양|용량)", text):
        return None
    rows = (last.get("data") or {}).get("checkouts") or []
    if len(rows) != 1:
        return None
    old = rows[0].get("name") or ""
    words = item_phrases(old, MISS_WORDS)
    if len(words) != 1 or set(item_phrases(text, MISS_WORDS)) - words.keys():
        return None
    word = next(iter(words))

    def amount(name):
        # Compare a single labelled measure. Multi-packs and mixed units need a separate explicit selection.
        sizes = list(SIZE.finditer(name))
        if len(sizes) != 1 or re.search(r"[x×*]\s*\d", name, re.I):
            return None
        value, unit = sizes[0].groups()
        if not value[0].isdigit():
            return None
        factor, unit = {"kg": (1000, "g"), "l": (1000, "ml")}.get(unit.lower(), (1, unit.lower()))
        return float(value) * factor, unit

    before = amount(old)
    if not before:
        return None
    matches = []
    for row in shelf:
        name = row.get("name") or ""
        size = amount(name)
        if word in name and size and size[1] == before[1] and size[0] < before[0]:
            matches.append(row)
    return word, matches


def inquiry(text, names, shelf):
    words = item_phrases(text, MISS_WORDS)
    if len(words) != 1 or (not NO_ALTERNATIVE.search(text) and re.search(r"대체품.{0,15}(?:괜찮|좋|주세요|가능)", text)):
        return None
    word, phrase = next(iter(words.items()))
    family = {sku: name for sku, name in names.items() if word in name}
    if not family:
        return None
    # One variety distinguishes this SKU from other SKUs in the same product family.
    labels = varieties(word, phrase, family.values())
    grades = set()
    for m in GRADE.finditer(text):
        grade = m[1].upper()
        grades.update("ABC"[:"ABC".index(grade)+1] if text[m.end():].lstrip().startswith("이상") else
                      "ABC"["ABC".index(grade):] if text[m.end():].lstrip().startswith("이하") else [grade])
    phrase = pack_request(phrase)
    sizes = list(SIZE.finditer(phrase))
    if not (labels or grades or sizes):
        return None
    candidates = {sku for sku, name in family.items() if all(t in name.lower() for t in labels) and pack_fits(phrase, name)}
    terms = [(row["sku"], row["grade"], None) for row in shelf if row["sku"] in candidates and
             (not grades or row["grade"] in grades)]
    wanted = next(iter(family[sku] for sku in candidates)) if len(candidates) == 1 else phrase.strip()
    if len(grades) == 1:
        wanted += " " + next(iter(grades)) + "등급"
    return word, wanted, terms


def handle(call, args, shelf, forecast):
    """call() runs the forged handler. All inventory, expiry, pricing and holds stay there."""
    text = order_quantity(args["text"])
    quote = information_only(text)
    # Multiple product questions skip inquiry(). A different tea count requires
    # a fresh choice, including when another requested product is unavailable.
    if re.search(r"\d\s*(?:티백|t)(?![a-z])", text, re.I):
        words = item_phrases(text, MISS_WORDS)
        tea = words.get("둥굴레차")
        if tea and len(words) > 1 and not any(
                "둥굴레차" in row.get("name", "") and pack_fits(pack_request(tea), row["name"]) for row in shelf):
            quote = True
    cap = total_budget(text)
    history = args.get("history") or []
    prior = history[-1].get("substitute") if history else None
    names = {r["sku"]: r["name"] for r in [*forecast, *shelf] if r.get("sku") and r.get("name")}
    by_name = {(r["name"], r["grade"]): r["sku"] for r in shelf if r.get("name") and r.get("grade")}

    def invoke(sentence, terms=None):
        if cap is not None:
            terms = under_budget(shelf, terms, cap)
        if quote or (cap is not None and not terms):
            terms = []
            if not sentence.endswith(QUOTE_ONLY):
                sentence += QUOTE_ONLY
        options = dict(args, text=sentence)
        if terms is not None:
            options["_checkout_terms"] = terms
        out = call(options)
        if (cap is not None or quote) and out.get("ok") and isinstance(out.get("result"), dict):
            result = out["result"]
            data = result.get("data") or {}
            if cap is not None and (data.get("checkouts") or data.get("checkout_jwt")):
                if len(data.get("checkouts") or []) != 1 or not valid_checkout(out, terms):
                    return message("요청하신 총액 범위를 확인할 수 없어 결제서를 제공하지 않습니다.")
            add_estimate(result, shelf, cap)
        return out

    def message(reply, offer=None):
        result = {"reply": reply, "data": {"checkouts": []}, "state": "input_required"}
        if offer:
            result["substitute"] = offer
        return {"ok": True, "result": result}

    def quoted_offer(reply, word, intro, allowed):
        for match in QUOTE.finditer(reply):
            name, grade, price = match["name"], match["grade"], int(match["price"])
            sku = by_name.get((name, grade))
            if not sku or word not in name or not allowed(sku, grade, price):
                continue
            expiry_minute = quote_minute(match)
            offer = dict(word=word, name=name, sku=sku, grade=grade, price=price,
                         expiry_minute=expiry_minute, warranty=int(match["warranty"]))
            return message(f"{intro}보유 등급: {grade}. 대체 상품: {match[0]}\n"
                           "이 상품을 원하시면 선택해 주세요. 선택 전에는 예약하지 않습니다.", offer)
        return None

    # The multi-item handler can sign both sides of "X 대신 Y" before a reply
    # filter can intervene. Ask for a clean selection before invoking the signer.
    # A different package of the same good is handled by the pack check instead.
    excluded = sorted({m[1] for m in EXCLUDED_GOOD.finditer(text)
                       if any(word_matches(m[1], row.get("name")) for row in shelf)})
    if excluded:
        return message(f"{', '.join(excluded)} 제외 요청을 확인했습니다. 예약하거나 결제서를 발급하지 않았습니다. "
                       "대신 원하시는 상품 이름과 규격만 알려 주시면 해당 상품의 재고와 가격을 확인하겠습니다.")

    if history and args.get("claimed_from") and args.get("context_id") and not quote and cap is None:
        accepted = accepted_quote(text, history[-1], shelf)
        if accepted:
            name, terms = accepted
            out = invoke(f"{name} {terms[0][1]}등급. {text}", terms)
            if valid_checkout(out, terms):
                return out
            return message("직전 견적의 상품·등급·가격·기한을 다시 확인할 수 없어 결제서를 제공하지 않았습니다.")

    smaller = smaller_pack(text, history[-1], shelf) if history else None
    if smaller:
        word, candidates = smaller
        if candidates:
            choices = {(row["sku"], row["grade"]) for row in candidates}
            products = ". ".join(dict.fromkeys(row["name"] for row in candidates))
            out = invoke(f"{products}. 실제 가격과 소비기한을 알려 주세요." + QUOTE_ONLY, [])
            if not out.get("ok") or (out.get("result") or {}).get("ok") is False:
                return message(f"{word}의 더 작은 포장은 실재고를 확인하지 못했습니다. 다시 문의해 주세요.")
            offer = quoted_offer((out.get("result") or {}).get("reply", ""), word, "더 작은 포장이 있습니다. ",
                                 lambda sku, grade, price: (sku, grade) in choices)
            if offer:
                return offer
        return message(f"{word}의 더 작은 포장은 현재 없습니다.")

    if prior and not re.search(r"지난번|원래|처음에|다시\s*들어", text):
        item_words = item_phrases(text, MISS_WORDS)
        accepts_single = SINGLE_ACCEPT.fullmatch(text)
        references = REFERENCE.search(text) or prior["name"] in text or accepts_single
        fits_offer = pack_fits(pack_request(text), prior["name"])
        same_pack = SIZE.search(text) and fits_offer
        grades = {m[1].upper() for m in GRADE.finditer(text)}
        amounts = [int(v.replace(",", "")) for v in re.findall(r"(\d[\d,]*)\s*(?:credits?|크레딧|원)", text, re.I)]
        named = varieties(prior["word"], text, [n for n in names.values() if prior["word"] in n])
        same_variety = all(t in prior["name"].lower() for t in named)
        if NO_ALTERNATIVE.search(text):
            if not item_words or set(item_words) == {prior["word"]} and references:
                return message("알겠습니다. 제안한 대체 상품은 예약하지 않았습니다.")
        elif same_variety and (not item_words or set(item_words) == {prior["word"]}) and (references or same_pack):
            if ((ACCEPT.search(text) or accepts_single) and fits_offer and (not grades or grades == {prior["grade"]})
                    and (not amounts or min(amounts) >= prior["price"])
                    and not re.search(r"먼저|보내지|하지\s*마|생각|고민|다시\s*들어|지난번", text)):
                terms = [(prior["sku"], prior["grade"], prior["price"], prior["expiry_minute"], prior["warranty"])]
                # Keep additional buyer conditions when expanding a reference like "그걸로 살게요".
                life = re.search(r"(?:소비기한|유통기한|기한|남은\s*기간)[^.!?,\n]{0,35}?(?:\d+(?:\.\d+)?\s*(?:시간|일)|하루|이틀)\s*이상", text)
                selected = f"{prior['name']} {prior['grade']}등급 {prior['price']} credits"
                out = invoke(f"{selected} {life[0] if life else ''}. {text}", terms)
                if valid_checkout(out, terms):
                    return out
                return message("선택하신 대체 상품을 안내한 조건 그대로 판매할 수 없습니다. 예약하지 않았습니다.")
            return message("제안한 조건으로 구매를 원하시면 상품을 선택해 주세요.", prior)
        elif not item_words:
            return message("대체 상품을 예약하지 않았습니다. 구매를 원하실 때 상품을 선택해 주세요.", prior)

    request = inquiry(text, names, shelf)
    if not request:
        return invoke(text)
    word, wanted, terms = request
    # A grade preference and a price preference can conflict. The signer
    # cannot establish which of two grades is cheapest after individual discounts.
    if (len({s for s, _, _ in terms}) == 1 and len({g for _, g, _ in terms}) > 1
            and not GRADE.search(text) and not NO_ALTERNATIVE.search(text)
            and re.search(r"최저가|(?:가장|제일)\s*(?:싼|저렴|값싼)", text)):
        prices = sorted((i["price"], i["grade"]) for i in shelf
                        if (i.get("sku"), i.get("grade"), None) in terms
                        and type(i.get("price")) is int and i["price"] > 0)
        labels = " / ".join(f"{g}등급 {p:,}원(총액 {standard_total(p):,}원)" for p, g in prices)
        intro = f"{word} 1개 일반 진열가 기준 {labels}. " if len(prices) == len(terms) else ""
        return message(intro + "등급에 따라 남은 기한이 다릅니다. 원하는 등급을 선택해 주시면 "
                       "실제 재고와 적용 가격을 확인하겠습니다. 아직 예약하거나 결제서를 발급하지 않았습니다.")
    no_alternative = NO_ALTERNATIVE.search(text)
    sentence = text
    if not terms and not no_alternative:
        # Ask once, within the original turn, so a quote does not inflate the visit and wanted logs.
        alt = next((r for r in shelf if word in r.get("name", "")), None)
        if alt:
            # The quote is an information request. The scope is empty even if the handler wants to sign.
            sentence = GRADE.sub("등급", text) + f" 대체 후보 {alt['name']}의 실제 조건도 알려 주세요."
    direct = invoke(sentence if terms else sentence + QUOTE_ONLY, terms)
    if valid_checkout(direct, terms):
        return direct
    result = direct.get("result") or {}
    has_checkout = (result.get("data") or {}).get("checkouts") or (result.get("data") or {}).get("checkout_jwt")
    if terms and not has_checkout and result.get("ok") is not False and not re.search(r"없습니다|없어요|품절", result.get("reply", "")):
        return direct
    if no_alternative:
        if terms and not has_checkout and result.get("ok") is not False:
            return direct
        return message(f"{wanted}: 요청하신 조건으로 판매할 수 있는 재고가 없습니다.")
    offer = quoted_offer(result.get("reply", ""), word, f"{wanted}: 요청 조건에 맞는 재고가 없습니다.\n",
                         lambda sku, grade, price: not permitted(terms, sku, grade, price))
    if offer:
        return offer
    return message(f"{wanted}: 요청하신 조건으로 판매할 수 있는 재고가 없습니다.")


def valid_checkout(out, terms):
    rows = ((out.get("result") or {}).get("data") or {}).get("checkouts") or []
    return bool(rows) and all(permitted(terms, r.get("sku"), r.get("grade"), r.get("price"),
                                         r.get("expires_at"), r.get("warranty_hours")) for r in rows)
