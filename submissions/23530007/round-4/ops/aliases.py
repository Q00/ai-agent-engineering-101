#!/usr/bin/env python3
"""What each product is called (user 11-27: "검색되는 혹은 호출되는 단위를 사전에 지정해놓으면 안돼?").

The handler used to split whole catalog names into words, so adjectives in a name ("아삭한 식감 신선한 향긋함") became
search words: "총각김치, 신선한 걸로요" found 부추 first, and "고구마스틱" was cut to "고구마". This file fixes the
words in advance: for every SKU we hold, target or chose to open, the names customers use for it (owner list first,
then the product's core nouns from the catalog name minus brands, sizes and adjectives). The handler matches the
customer's text against these words only, longest word first, and treats adjectives as grade wishes, not products.

Writes state/aliases.json {"built_at", "sku": {sku: [words, longest first]}, "word": {word: [sku, ...]},
"modifiers": [words that are never products]}.
    .venv/bin/python ops/aliases.py          build and print a sample
"""
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

# words that describe, never name, a product (customer text and catalog names alike)
MODIFIERS = ["신선한", "신선", "싱싱한", "싱싱", "좋은", "넉넉한", "큰", "작은", "국내산", "국산", "수입", "정식수입", "무항생제",
             "동물복지", "유기농", "무농약", "프리미엄", "대용량", "소포장", "가정용", "상등급", "특대", "대", "중", "소", "당일수확",
             "아삭한", "향긋함", "향긋한", "식감", "팔방미인", "필수", "본사공식", "본사직영", "단독", "청정", "건강한", "자연방사",
             "햇", "햅", "무라벨", "빈병회수", "손질", "Fresh", "fresh", "GAP인증", "인증", "골라담기", "옛날", "간식", "주전부리",
             "내외", "세트", "모듬", "채소", "오리지널", "단단한", "키운", "천연암반수로", "상온보관", "단일품종", "구이용", "제철과일",
             "대용량과자", "소프트", "데코", "난각번호", "선물세트", "묶음", "골라", "맛있는", "고소한", "담백한", "부드러운", "바삭한"]
# owner list: what customers call our staples and leaders (first word = the main one)
OWNER = {
    "Gab7c8b3d": ["계란 20구", "계란", "달걀", "유정란", "계란 한 판"],
    "G02f9f99c": ["총각김치", "알타리김치", "알타리 무김치", "알타리"],
    "G35745411": ["시금치"],
    "G159be1f8": ["취나물", "나물"],
    "G0011e806": ["우유", "멸균우유"],
    "G82c2dc86": ["자반고등어", "고등어", "고등어 한 손"],
    "G045659e8": ["손질 가자미", "가자미"],
    "G0d8316fb": ["두절 가자미", "가자미"],
    "G6e208aec": ["삼겹살", "돼지고기 삼겹살", "구이용 삼겹살"],
    "G010b96aa": ["고구마스틱", "고구마 스틱", "고구마과자"],
    "G3314c8d9": ["스파게티", "스파게티면", "파스타", "파스타면"],
    "G0746760c": ["둥굴레차", "둥굴레"],
    "G3c4127d8": ["쌀 2kg", "햅쌀 2kg", "쌀"],
    "G08f8a849": ["쌀 5kg", "새청무 쌀", "쌀"],
    "G0467ce40": ["씻어나온쌀", "쌀 5kg", "쌀"],
    "G00b8acf0": ["생수 2L", "생수 2리터", "생수", "물"],
    "G36ca7485": ["사과 2kg", "사과"],
    "G5c96ee78": ["실큰두부", "두부"],
    "Gd0204ca5": ["연두부", "두부"],
    "G1f5bc355": ["쌈채소", "쌈"],
    "G180066f2": ["칼국수"],
    "G07add4b9": ["메밀소바", "소바"],
    "Gee21123c": ["포기김치", "김장김치"],
    "G09a52e88": ["조미김", "재래김", "구운김", "전장김", "광천김", "김"],   # owner 12-03 '김도 하나 들여봐' (김치 is longer, so it still wins)
    "Gb5f1ef48": ["오징어두루치기"],
    "Ge7c7a1f6": ["크리넥스", "두루마리 휴지", "휴지", "화장지"],
    "G78043c87": ["단팥빵", "팥빵", "빵"],
    "Gfd644e44": ["치아바타", "빵"],
    "G1ba9b0de": ["짜장면", "짜장"],
    "Gca37a3a4": ["햇반", "즉석밥", "밥"],
    "G331443fd": ["떡볶이", "떡볶기"],
    "Gc0a4ff6a": ["망고", "냉동 망고", "망고다이스"],
    "G6d1c997b": ["된장", "재래식 된장"],
    "G65142db1": ["청국장", "강된장"],
    # 11-29 01:25: appliance names customers use (the catalog words were 하이브리드/스프링, 중소기업/벽걸이)
    "G0667d440": ["매트리스", "침대 매트리스", "지누스"],
    "G7f82f04e": ["TV", "티비", "텔레비전", "메가TV"],
    "G82f7c287": ["밥솥", "전기밥솥"],
    "G84e88e11": ["건조기", "빨래건조기"],
}


# 11-29 01:20 (owner '2번': unrelated suggestions): words of a catalog name that name something else in a customer's
# mouth - "건조기" hit 월계수 잎 (건조), "에어컨" hit the mattress (에어) - never become alias words
NOT_ALIAS = {"건조", "에어", "인기", "명품", "모음", "가벼운", "실버", "일반형", "무료배송", "듬뿍", "든든한", "용량업", "냉동",
             "원룸", "고시원", "기간"}


def core_words(name):
    n = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", name or "")
    n = re.sub(r"[0-9]+(\.[0-9]+)?\s*(kg|g|ml|mL|L|l|개입|개|구|봉|팩|병|캔|입|매|미|인분|인|롤|T|m|x|X|×)", " ", n)
    n = re.sub(r"[/,·+*&~%]|x\s*\d+", " ", n)
    out = []
    for w in n.split():
        w = w.strip(".-_'\"")
        if len(w) < 2 or w in MODIFIERS or w in NOT_ALIAS or re.search(r"[0-9]", w) or re.fullmatch(r"[0-9A-Za-z.]+", w):
            continue
        if any(w.startswith(m) and len(w) - len(m) < 2 for m in MODIFIERS):
            continue
        out.append(w)
    return out[:4]


# 11-27: customers often ask by kind ("과일 있어요?", "생선", "반찬") - those words point to the SKUs of that leaf we hold
CATEGORY = {"과일": ["신선과일"], "채소": ["신선야채"], "야채": ["신선야채"], "나물": ["신선야채", "반찬/젓갈"],
            "반찬": ["반찬/젓갈"], "밑반찬": ["반찬/젓갈"], "생선": ["신선생선", "가공/조리 생선"], "고기": ["기타 육류", "신선육류"],
            "과자": ["과자"], "간식": ["과자"], "음료": ["주스/코코아/생수"], "차": ["커피/차"], "커피": ["커피/차"], "빵": ["빵"],
            "면": ["국수/파스타/누들"], "국수": ["국수/파스타/누들"], "라면": ["국수/파스타/누들"], "김치": ["김치"],
            "요거트": ["요거트"], "요구르트": ["요거트"], "양념": ["소스/양념/조미료", "찌개/탕류/장류"], "장류": ["찌개/탕류/장류"],
            "생활용품": ["티슈/면봉/데오그란트"]}


def build(cfg, now=None):
    now = now or time.time()
    db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
    names = {r[0]: r[1] for r in db.execute("select sku, name from catalog")}
    leaf = {r[0]: r[1] for r in db.execute("select sku, leaf from catalog")}
    db.close()
    params = S.read_json(OPS / "params.json", {}) or {}
    dp = params.get("depth") or {}
    inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    skus = set(u.get("sku") for u in inv) | set(dp.get("targets") or {}) | set((dp.get("flow") or {}).get("expand") or []) \
        | set(((dp.get("flow") or {}).get("h24_allow") or {})) | set(OWNER)
    by_sku, by_word = {}, {}
    for s in sorted(x for x in skus if x in names):
        words = list(OWNER.get(s, []))
        for w in core_words(names[s]):
            if w not in words:
                words.append(w)
        words = sorted(dict.fromkeys(words), key=lambda w: -len(w.replace(" ", "")))
        by_sku[s] = words
        for w in words:
            by_word.setdefault(w, []).append(s)
    # 11-27 (owner: "코드 말고 이름으로 대답해야지"): the name to show customers for every SKU we may mention
    short = ((params.get("forum_leaders") or {}).get("short") or {})
    display = {}
    for s in by_sku:
        n = short.get(s) or (OWNER.get(s) or [None])[0]
        if not n:
            n = re.sub(r"\[[^\]]*\]\s*", "", names[s]).split("/")[0].strip()
            n = n[:24]
        display[s] = n
    held = {u.get("sku") for u in inv if str(u.get("grade") or "")[:1] in ("A", "B")}
    cat = {w: sorted(s for s in held if leaf.get(s) in leaves) for w, leaves in CATEGORY.items()}
    cat = {w: v for w, v in cat.items() if v}
    out = {"built_at": int(now), "sku": by_sku, "word": by_word, "category": cat, "display": display, "modifiers": MODIFIERS,
           "rule": "match the customer's text against these words only, longest first; modifiers are grade wishes (A/B first), never products; when no product word matches, a category word lists the A/B items we hold of that kind"}
    p = cfg["dir"] / "state" / "aliases.json"
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(p)
    return out


if __name__ == "__main__":
    o = build(S.config())
    print(len(o["sku"]), "SKUs,", len(o["word"]), "words")
    for s in list(o["sku"])[:400]:
        if s in OWNER or s in ("G42d033fd", "G1f5bc355", "G7debc60c"):
            print(f"  {s}: {o['sku'][s]}")
