"""Build shop/lexicon.json: the product words customers actually use that the catalog also carries.

    python build_lexicon.py            # writes shop/lexicon.json and prints what it found

A term is a word (2+ Hangul letters, particles stripped) that customers used at least MIN_USES times in buyer forum
posts and our A2A talks, that appears in at least one catalog product name (spaces ignored), and that is not a
general word (STOP). The output also lists frequent customer words the catalog does not carry, for GROUPS review.
"""
import collections
import json
from pathlib import Path
import re
import sqlite3

from shop.lexicon import GROUPS, HERE, flat

MIN_USES = 4
PARTICLE = re.compile(r"(이랑|랑|하고|이나|이요|이에요|예요|에서|으로|까지|부터|은|는|이|가|을|를|도|만|에|로|의|와|과|나|요)$")
# general words customers write that happen to appear inside some product name
STOP = set("""들어오 먹고 짜리 정도짜리 오늘 등급 재고 기한 해서 물건 시간 다른 다시 지금 소비기한 보증 대신 가게 상품 아마 단골 사지 급한 정직한 마트
국내산 그대 시장 품목 묶음 거라 입고 저녁 않고 사세 그래 개입 구매 판매 손질 모듬 우리 미리 도매 포장 모두 기분 사고 마음 낱개 한번
로얄 필요 대기 중량 두고 자주 일반 않아 가정용 가전 가구 생각 주고 차이 아침 점심 하루 내일 이번 가격 정도 조금 소량 대용량 신선
당일 수확 인증 세트 상등급 특대 프리미엄 정품 본사 공식 무료 배송 행사 할인 원산지 수입 냉장 냉동 실온 상온 보관 가족 아이 아이들
집에서 먹을 반찬으로 혼자 한끼 간단 건강 맛있는 좋은 최고 국산 무농약 유기농 친환경 노르웨이산 무항생제 난각번호 소포장 무가당
오래 문구 하와 전부 하세 직접 식품 라고 인세트 장터 예약 제품 이미 건지 들어 꼬불 아예 알고 구워 내외 사러 설치비 맛있게 대화 이런
인분 하우스 여러 에서 살림 정보 포함 하나 남아 상온보관 가지 맛있 맞아 이라 대체 보이 용량 여유 넣어 신선한 원하 약속 환불 특가 나온
오진 전라 함께 사이즈 포대 떨이 구매라 와이드 소프트 데코 표시 신라명 용도 담백한 보장 두절 재료 실속 연락 독도사 군산 엄마손 다담
""".split())


def customer_words(root):
    db = sqlite3.connect(root / ".runtime" / "market.sqlite")
    texts = [t for t, in db.execute("select text from forum where role='buyer'")]
    db.close()
    talk = root / "logs" / "talk.jsonl"
    if talk.is_file():
        texts += [json.loads(line).get("text") or "" for line in talk.read_text(encoding="utf-8").splitlines() if line.strip()]
    uses = collections.Counter()
    for text in texts:
        for word in set(re.findall(r"[가-힣]{2,}", text or "")):
            word = PARTICLE.sub("", word)
            if len(word) >= 2:
                uses[word] += 1
    return uses, len(texts)


def build(root=Path(".")):
    catalog = json.loads((root / ".runtime" / "catalog-live.json").read_text(encoding="utf-8"))
    names = [flat(row.get("name")) for row in catalog if isinstance(row, dict)]
    blob = "\n".join(names)
    uses, documents = customer_words(root)
    terms, unmatched = {}, {}
    try:
        active = set(json.loads(HERE.read_text(encoding="utf-8")).get("terms") or ())
    except (OSError, ValueError):
        active = set()
    candidates = {}
    for word, n in uses.most_common():
        if n < MIN_USES:
            break
        if word in STOP:
            continue
        hits = sum(1 for name in names if word in name)
        if hits and (word in active or not active):
            terms[word] = {"uses": n, "skus": hits}
        elif hits:
            # 12/3: with 6,000 texts the rule let ~250 everyday words in ("가능", "주문", "상황", "하고") and replies
            # read "말씀하신 가능은 지금 없습니다". New words wait here for review; the active set stays as checked.
            candidates[word] = n
        else:
            unmatched[word] = n
    for word in active - set(terms):
        if any(word in name for name in names) and word not in STOP:
            terms[word] = {"uses": uses.get(word, 0), "skus": sum(1 for name in names if word in name)}
    for head, variants in GROUPS.items():
        for word in variants:
            if word in blob:
                terms.setdefault(word, {"uses": uses.get(word, 0), "skus": sum(1 for name in names if word in name)})
    try:
        previous = json.loads(HERE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = {}
    learned = previous.get("learned") or {}
    from shop.lexicon import LEARNED_FILE
    try:
        tool_learned = json.loads(LEARNED_FILE.read_text(encoding="utf-8"))   # written by wholesale_ops
    except (OSError, ValueError):
        tool_learned = {}
    unmatched = {word: n for word, n in unmatched.items() if word not in learned and word not in tool_learned}
    body = {"catalog": len(names), "documents": documents, "min_uses": MIN_USES, "learned": learned,
            "learned_checked_at": previous.get("learned_checked_at"),
            "terms": sorted(terms, key=lambda w: -terms[w]["uses"]), "counts": terms,
            "candidates": dict(sorted(candidates.items(), key=lambda kv: -kv[1])[:300]),
            "unmatched_customer_words": dict(list(unmatched.items())[:80])}
    HERE.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
    return body


if __name__ == "__main__":
    result = build()
    print(f"{len(result['terms'])} terms from {result['catalog']} SKUs and {result['documents']} customer texts")
    print("top terms:", result["terms"][:60])
    print("customer words the catalog lacks:", list(result["unmatched_customer_words"].items())[:40])
