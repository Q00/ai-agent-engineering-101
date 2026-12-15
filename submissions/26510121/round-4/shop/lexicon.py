"""Product vocabulary: the words customers use for our goods, their synonyms, and space-insensitive matching.

Built from the whole catalog (5,629 SKUs) and the village's own words (buyer forum posts and our A2A talks) by
build_lexicon.py into lexicon.json. Customers wrote 새청무쌀 for "새청무 쌀", 상추/잎채소 for 쌈채소, 달걀 for 계란, and
세탁세제 91 times for a product the catalog only calls 세제; a fixed list of 23 product words matched none of these.

GROUPS are hand-checked: every variant names the same kind of product as its head word. The head word is what
we search shelves and the catalog with; every variant in a group also counts as that product.
"""
import json
from pathlib import Path
import re

HERE = Path(__file__).with_name("lexicon.json")
LEARNED_FILE = Path(".runtime") / "wholesale_ops" / "lexicon-learned.json"   # written by the forged wholesale tool

GROUPS = {
    "계란": ("달걀", "유정란", "특란", "왕란", "계란"),
    "쌈채소": ("상추", "잎채소", "쌈야채", "쌈채소"),
    "두부": ("연두부", "순두부", "실큰두부", "두부"),
    "소고기": ("쇠고기", "한우", "소고기"),
    "돼지고기": ("삼겹살", "목살", "돼지고기"),
    "우유": ("흰우유", "우유"),
    "요거트": ("요구르트", "그릭요거트", "요거트"),
    "귤": ("감귤", "밀감", "귤"),
    "생수": ("샘물", "먹는물", "생수"),
    "휴지": ("화장지", "두루마리", "크리넥스", "티슈", "휴지"),
    "키친타올": ("키친타월", "키친타올"),
    "세제": ("세탁세제", "액체세제", "가루세제", "세제"),
    "스파게티": ("파스타", "스파게티"),
    "소면": ("국수면", "소면"),
    "쌀": ("백미", "흰쌀", "햅쌀", "쌀"),
}
VARIANT = {variant: head for head, variants in GROUPS.items() for variant in variants}


# words customers use about the purchase itself, never goods to stock or to report missing ("가게 지갑 기준 서명")
MARKET_WORDS = {"지갑", "기준", "결제", "결제서", "서명", "등급", "가게", "보증", "인증서", "소비기한", "기한", "재고", "가격",
                "포장", "상품", "총액", "수수료", "확인", "조건", "대체품", "포럼", "게시글", "게시판", "크레딧", "사이즈", "수량",
                "용량", "중량", "보관", "원산지", "품목", "목록", "주문", "구매", "할인", "단골", "장보기", "물건"}


ASKED_ITEM = re.compile(r"([가-힣A-Za-z]{1,10})\s*(?:은|는|도|이|가)?\s*(?:(?:지금|오늘|현재|혹시)\s*)?(?:실제\s*)?(?:재고(?:가|도|는)?\s*(?:실제로\s*)?(?:있|되|없)"
                        r"|있나요|있습니까|있으면|취급|찾는|찾습|찾고|찾아요"
                        r"|어떻습니까|어떤가요|어때요|어떠신가요)")   # 12/8 "휴대전화는 어떻습니까?" went unanswered
SINGLE_GOODS = {"빵", "쌀", "떡", "무", "배", "귤", "파", "김", "차", "굴", "밤", "감", "잣", "콩", "흙"}   # one-syllable goods
NOT_ITEM = {"오늘", "지금", "현재", "실제", "혹시", "그리고", "혼자", "판매", "같이", "함께", "가능", "구매", "남은", "아직",
            "정말", "정도", "조건", "실재고", "재고", "그것", "그거", "이것", "저것", "가게", "여기", "거기", "있는",
            "완제품", "즉석", "건면", "상품명", "제품", "물건", "소량", "대용량", "실제로", "모두", "전부", "낱개", "소포장", "묶음", "송이", "이제", "그럼", "우선", "먼저", "다음", "따로", "또", "더", "별도", "안팎", "내외", "남짓", "재고로",
            "돼서", "되서", "해서", "돼요", "되면", "분량", "새로", "남아", "상자", "단품"}   # 12/4 02:40: "때가 돼서" -> "돼서는 지금 없습니다"       # forms and sizes, not goods


CONJUNCT = re.compile(r"(?<![가-힣A-Za-z])([가-힣A-Za-z]{1,10}?)(?:이나|나|이랑|랑|하고)\s+(?:[가-힣]{1,6}\s+)?$")
PEOPLE = {"남편", "아내", "아이", "아이들", "애들", "가족", "부모", "부모님", "엄마", "아빠", "손님", "친구", "동생", "형님",
          "언니", "누나", "오빠", "할머니", "할아버지", "손주", "자녀", "식구", "이웃", "점심", "저녁", "아침", "간식용"}


# 12/4 03:58: "생국화 한 송이를 찾소", "생국화 한 송이 재고와 상태" went unanswered twice (송이, 를, 재고 were missing)
COUNTED_ITEM = re.compile(r"(?<![가-힣])([가-힣]{2,10}?)(?:을|를|도|은|는)?\s+(?:한|두|세)\s*(?:병|통|개|팩|봉지|봉|상자|박스|단|묶음|포대"
                          r"|송이|켤레)(?:만|정도|짜리)?(?:을|를|와|과|의|가|이|는|도)?\s*(?:찾|사|구|필요|있|재고)")


def COUNTED_ITEM_words(text):
    """Goods named with a count ("들기름 한 병"): a named product, not a category browse."""
    return [m.group(1) for m in COUNTED_ITEM.finditer(text or "")
            if m.group(1) not in NOT_ITEM and m.group(1) not in GENERIC and m.group(1) not in MARKET_WORDS]


def asked_items(text):
    """Things asked about by the question's shape ("셔틀콕은 재고가 있나요", "노트북 있으면", "현미 취급"), including
    words the lexicon does not know; purchase vocabulary and fillers are dropped."""
    out = []
    for match in COUNTED_ITEM.finditer(text or ""):
        word = match.group(1)
        if word not in NOT_ITEM and word not in MARKET_WORDS and word not in GENERIC and word not in out:
            out.append(word)                            # "들기름 한 병 찾고 있어요" (12/3 19:32)
    for match in ASKED_ITEM.finditer(text or ""):
        word = re.sub(r"(?:은|는|도|이|가|을|를)$", "", match.group(1))
        word = re.sub(r"(?:에는|에도|에서|에|으로도|으로|로도|로는)$", "", word)   # "재고에는", "소량으로", "제품으로도"
        word = re.sub(r"(?<=[가-힣])만$", "", word)                 # "빵만" (only bread)
        word = re.sub(r"짜리$", "", word)                         # "정도짜리", "한 개짜리"
        word = re.sub(r"(?<=[가-힣])씩$", "", word)                 # 12/4 14:15 "소량씩" -> 소량 (a size word)
        if match.start(1) > 0 and text[match.start(1) - 1].isdigit():
            continue                                    # 12/3: "80g 16입만 찾고" answered as "입만은 없습니다"
        if len(word) >= 3 and re.search(r"(?:서|고|며|니|라|는데|되어|하여)$", word) and word not in TERMS:   # 12/4 "봤는데"
            continue                                    # "차가 떨어져서 찾습니다": a verb, not a product
        if len(word) >= 3 and word.endswith("용") and word not in TERMS:
            continue                                    # "찌개용", "간식용": what it is for
        words = [word]
        # 12/3: "세면용품이나 화초 흙도 재고 있으면" - the first of two joined goods went unanswered; only a goods
        # word is taken this way, never "남편이나"
        joined = CONJUNCT.search(text[max(0, match.start() - 24):match.start()])
        if joined and joined.group(1) not in PEOPLE and joined.group(1) not in NOT_ITEM:
            words.insert(0, joined.group(1))
        for word in words:
            before = re.search(r"([가-힣A-Za-z]{2,10})\s+" + re.escape(word), text)
            if before and (before.group(1) in TERMS or before.group(1) in VARIANT or before.group(1) in out):
                continue                                # "노트북 본체", "총각김치 2kg": part of the product before it
            if re.search(r"(?:한|할|된|있는|없는|좋은|맞는)$", word) and word not in TERMS:
                continue                                # 12/3: "판매 가능한 재고" answered as "가능한은 없습니다"
            if any(word.endswith(g) for g in GENERIC):
                continue                                # "신선야채", "제철채소": a kind of goods, answered as a category
            if (len(word) >= 2 or word in SINGLE_GOODS) and word not in NOT_ITEM and word not in MARKET_WORDS \
                    and word not in out:
                out.append(word)
    return out


def goods(terms):
    """Product words only: purchase vocabulary is dropped."""
    return [t for t in terms if t not in MARKET_WORDS]


def flat(text):
    return re.sub(r"\s+", "", text or "")


def _load():
    try:
        body = json.loads(HERE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return (), {}
    try:
        extra = json.loads(LEARNED_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        extra = {}
    rows = {**(body.get("learned") or {}), **(extra if isinstance(extra, dict) else {})}
    learned = {word: row["head"] for word, row in rows.items()
               if isinstance(row, dict) and isinstance(row.get("head"), str)}
    return tuple(body.get("terms") or ()), learned


TERMS, LEARNED = _load()
# synonyms the model desk proposed and lexicon_learn.validate kept (hand-checked groups win on a clash)
VARIANT = {**LEARNED, **VARIANT}
# words that name one kind of product we could stock (not a brand alone, a shop or a broad category such as 채소):
# only these get a "we will stock it next window" promise when we lack them
PROMISABLE = {head for head in GROUPS} | {"취나물", "시금치", "콩나물", "부추", "총각김치", "포기김치", "배추김치", "깍두기",
              "고등어", "자반고등어", "가자미", "오징어", "연어", "멸치", "지리멸치", "두유", "커피", "둥굴레차", "보리차",
              "단팥빵", "고구마스틱", "라면", "칼국수", "된장", "청국장", "사과", "양파", "양배추", "닭가슴살", "치약",
              "칫솔", "청소포", "현미", "찹쌀", "그릭요거트", "참깨"}


# 12/2: "집 반찬으로 먹을 생선" matched "[반찬천국] 취나물" through the brand and a mackerel customer got a 취나물
# checkout. Category words name a kind of goods, not one product; category_listing answers them.
GENERIC_SKIP = {"차"}            # category words too short to look for in a sentence ("차가 떨어져서")
NOT_GOODS = {"들어오", "먹고"}    # 12/3: learned from chat ("소포장 들어오면 알려주세요" -> "들어오는 재고가 없습니다")
GENERIC = {"반찬", "생선", "채소", "야채", "과일", "나물", "과자", "간식", "식품", "고기", "간편식", "양념", "살림", "장류", "육류", "재료",
           "청소용품", "음료", "제품", "상품", "식재료"}


def terms_in(text, extra=()):
    """Product words in the text (spaces ignored), heads for variants, longest first and without words that are only
    part of a longer one found ("총각김치" drops "김치"), in the order they appear. Category words are left out."""
    body = flat(text)
    found = {}
    for word in {*TERMS, *VARIANT, *extra} - GENERIC - NOT_GOODS:
        if len(word) >= 3 and word.endswith("용"):
            continue                                    # learned "찌개용": what a product is for, not a product
        at = body.find(word)
        if at >= 0 and len(word) == 1 and not re.search(
                r"(?<![가-힣])" + re.escape(word) + r"(?:[은는이가도를을와과만나]|이나|이랑|랑|하고)?(?![가-힣])", text or ""):
            at = -1                                     # "보리쌀", "흰쌀은" for 쌀: not a bare 쌀 (spaces kept)
        if (at >= 0 and len(word) >= 2 and " " not in word and word not in (text or "")
                and re.search(re.escape(word[0]) + r"\s+" + re.escape(word[1:]), text or "")):
            at = -1                                     # 12/3: "게시글의 자반고등어" read as 의자 (chair)
        if at >= 0:
            found[word] = at
    kept = {w: at for w, at in found.items()
            if not any(w != other and w in other and found[other] <= at < found[other] + len(other) for other in found)}
    out = []
    for word, _ in sorted(kept.items(), key=lambda kv: kv[1]):
        head = VARIANT.get(word, word)
        if head not in out:
            out.append(head)
    return out


ACCESSORY = re.compile(r"꽂이|거치대|걸이|홀더|정리대|보관함|디스펜서|케이스")


def names_product(name, term):
    """True when a product name carries the term or any word of its group, the word ending a word of the name.
    12/3: laundry detergent ("세제") matched "이클립스 … 입냄세제거" (breath candy) for three customers."""
    text = name or ""
    if ACCESSORY.search(text) and not ACCESSORY.search(term):
        return False                                  # 12/3: a 칫솔꽂이 "… 칫솔걸이 치약 면도기" sold as 치약 and 칫솔
    joined = flat(text)                               # customers write "새청무쌀" for "새청무 쌀"
    return any(re.search(re.escape(w) + r"(?![가-힣])", text) or re.search(re.escape(flat(w)) + r"(?![가-힣])", joined)
               for w in GROUPS.get(term, (term,)))
