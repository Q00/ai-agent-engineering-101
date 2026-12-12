#!/usr/bin/env python3
"""product_dict.py: one dictionary of what the market sells and what customers call it (owner 11-29).

Until now five tools each matched the customer's words against raw product names with a word list of their own: 냉장 한돈
met the (냉장) soybean paste, 세제 met a breath mint (입냄세제거), 나물이나 did not meet 취나물. This builds one file from
/api/catalog, by code, every 20 minutes (data/product_dict.json):
  sku    -> name, kind, family (the customer's word for it, read off the name), group (the catalog's category leaf),
            spec (pack size), units (how many pieces a pack holds), shelf_hours, list_price
  family -> its SKUs, most sold on the market first
  alias  -> family (달걀 -> 계란)
and gives the three questions every tool asked in its own way one answer each:
  ask(text)        which families, groups and SKUs a customer's message names
  fits(text, sku)  'yes' the product is what they named / 'no' they named something else / 'unsure' they named nothing we know
  carried(word)    'food' | 'goods' the market has it / 'kind' a category of the market / None nothing like it
Unsure means: neither promise nor refuse nor block. Run as a script it scores itself on the real quotes of the last 48 h.
"""
import ast, json, re, sys, time, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import review_team  # noqa: E402  (its family and kitchen words)

ONE = "쌀김떡빵차물무파꿀콩잣밤배감"                          # one-syllable foods: read only as a whole word or a word's end
EXTRA = ("총각김치", "배추김치", "포기김치", "깍두기", "돼지고기", "소고기", "닭고기", "한돈", "한우", "갈비", "삼겹살", "목살", "명란젓", "젓갈", "어묵", "만두", "라면",
         "국수", "파스타", "커피", "녹차", "둥굴레차", "보리차", "주스", "탄산수", "맥주", "소주", "과자", "사탕", "초콜릿", "견과", "아몬드", "호두", "잡곡", "현미", "찹쌀", "보리",
         "청국장", "갈치", "조기", "삼치", "젤리", "스타킹", "사료", "곰탕", "즉석식품", "고구마", "감자", "양파", "마늘", "대파", "버섯", "토마토", "감귤", "귤", "단감", "바나나", "포도", "딸기", "복숭아", "소금", "설탕", "간장", "고추장", "된장",
         "참기름", "식용유", "단팥빵", "식빵", "소금빵", "즉석밥", "죽", "카레", "햄", "소시지", "참치", "김밥", "떡볶이", "치킨", "피자", "베개", "이불", "매트리스",
         "커튼", "러그", "쿠션", "행거", "선반", "수납장", "의자", "책상", "조명", "충전기", "케이블", "이어폰", "휴지통", "탈취제", "표백제", "치약", "칫솔")
ALIAS = {"생선": ["가자미", "고등어", "갈치", "조기", "삼치"], "고기": ["돼지고기", "소고기", "닭고기", "한돈", "한우", "삼겹살", "목살", "갈비"], "한돈": ["돼지고기", "삼겹살", "목살"],
         "돼지고기": ["한돈", "삼겹살", "목살"], "야채": ["채소", "시금치", "부추", "상추", "쌈채소"], "채소": ["시금치", "부추", "상추", "쌈채소", "콩나물"], "나물": ["취나물", "콩나물", "시금치"],
         "과일": ["사과", "감귤", "귤", "단감", "바나나", "포도", "딸기", "복숭아", "배", "감"], "잡곡": ["귀리", "현미", "보리", "찹쌀"], "차": ["녹차", "둥굴레차", "보리차"], "달걀": "계란", "유정란": "계란", "에그": "계란", "알타리": "총각김치", "총각무": "총각김치", "요구르트": "요거트", "그릭": "요거트", "야채": "채소", "돈육": "돼지고기",
         "후라이팬": "프라이팬", "커피포트": "전기포트", "주전자": "전기포트", "블렌더": "믹서", "휴지": "티슈", "화장지": "티슈", "물티슈": "티슈", "밥쌀": "쌀", "백미": "쌀", "햅쌀": "쌀"}
PLAIN = set("국내산 국산 재고 상품 상품명 가격 등급 기한 소비기한 유통기한 수량 실제 오늘 확인 결제서 결제 안녕하세요 판매 구매 가족 필요 조건 정도 안팎 냉장 냉동 신선 대용량 소포장 가정용 세트 "
            "특가 무료배송 시장 인증 서명 가게 지금 혹시 양념 손질 제철".split())


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"user-agent": "amazone-hq-dict"}), timeout=40) as r: return json.load(r)


# 12-03 (owner '상품 사전 업데이트해서 방지해'): the forum post's rice filter named two SKUs in code and judged every other rice
# sentence by A/B stock, so the C clearance 씻어나온쌀 5kg line was cut at 05:52. The post's short names and the staple rice
# SKUs live here; forumpost reads them from data/product_dict.json. The 쌀 family (147: 송편, 떡, 누룽지) is too wide for this.
POST_ALIAS = {"새청무 쌀 5kg": "G08f8a849", "새청무": "G08f8a849", "쌀 2kg": "G3c4127d8", "백미 2kg": "G3c4127d8", "쌀2kg": "G3c4127d8",
              "씻어나온쌀 5kg": "G0467ce40", "씻어나온쌀": "G0467ce40", "쌀5kg": "G0467ce40"}
STAPLE_RICE = ["G08f8a849", "G3c4127d8", "G0467ce40"]
NOT_RICE = re.compile(r"떡|누룽지|송편|과자|강정|미숫|쌀국수|떡국|식혜|막걸리|라이스|쌀가루|약과|한과|조청|튀밥")


def staple(name):
    return bool(re.search(r"쌀", name) and re.search(r"\d+\s?kg", name, re.I) and not NOT_RICE.search(name))


assert staple("2026년 햅쌀 씻어나온쌀 5kg 상등급") and not staple("영광 냉동 모시송편(통동부) 25개입 1.3kg") and not staple("쌀과자 1kg")


ONE_LETTER_SKIP = ("김", "밤")
NOT_CARRIED = ("세탁세제", "섬유유연제", "주방세제", "셔틀콕", "배드민턴")   # 12-05 daily missing-top-20 check
HONEST_NO = ("세탁세제", "세제", "세탁용품", "섬유유연제", "유연제", "치약", "칫솔", "구강위생")   # 12-05 20:5x: 세탁 -> 세탁용품 (세탁망 is carried)   # 12-05: not in the wholesale catalog
PARTNER_GROUPS = {                                         # word -> Kiro Select category words (words' partner line)
    "가구": (("가구", "침대", "매트리스", "소파", "의자", "수납장", "책상", "식탁", "옷장"), ("가구",)),
    "침구": (("침구", "이불", "베개", "토퍼"), ("침구",)),
    "가전": (("가전", "냉장고", "세탁기", "건조기", "청소기", "전자레인지", "오븐", "에어컨", "밥솥", "에어프라이어"), ("생활가전",)),
    "TV": (("TV", "티비", "텔레비전"), ("TV",)),
    "모니터": (("모니터",), ("모니터", "PC소품")),
}


def one_letter(by_fam, alias, skus):
    """One-letter family or alias words whose family holds at least one food SKU, less ONE_LETTER_SKIP."""
    food = lambda f: any((skus.get(s) or {}).get("kind") == "food" for s in by_fam.get(f, []))
    to = lambda w: alias.get(w) if isinstance(alias.get(w), list) else [alias.get(w)] if alias.get(w) else []
    return sorted(w for w in set(by_fam) | set(alias) if len(w) == 1 and w not in ONE_LETTER_SKIP and (food(w) or any(food(x) for x in to(w))))


assert one_letter({"쌀": ["a"], "김": ["a"], "빵": ["b", "a"], "녹차": ["a"], "커": ["b"]}, {"차": ["녹차"]}, {"a": {"kind": "food"}, "b": {"kind": "goods"}}) == ["빵", "쌀", "차"]


RICE_NOTE = "상품명의 상등급·특등급 등은 쌀 품질 등급(상품명의 일부). 시장 등급 A/B/C는 남은 유효기간 기준 상품 등급."


def rice_skus(skus):
    """family 쌀, or group 곡물 with 쌀 in the name (G29759c04 has no family); 떡·누룽지·쌀과자 and the like are not rice."""
    return sorted(k for k, v in skus.items() if (v.get("family") == "쌀" or ("곡물" in (v.get("group") or []) and "쌀" in v["name"]))
                  and not NOT_RICE.search(v["name"]))


assert rice_skus({"a": {"name": "새청무 쌀 5kg / 상등급", "family": "쌀", "group": []}, "b": {"name": "햅쌀 4kg 특등급", "family": None, "group": ["곡물"]},
                  "c": {"name": "쌀과자 1kg", "family": "쌀", "group": []}, "d": {"name": "귀리 1kg", "family": "귀리", "group": ["곡물"]}}) == ["a", "b"]


def build(root, market="https://market.ourolabs.ai", catalog=None):
    catalog = catalog or get(f"{market}/api/catalog")
    alias = dict(ALIAS)
    try: alias.update(json.loads((Path(root) / "hq" / "dict_overlay.json").read_text(encoding="utf-8")).get("alias") or {})   # words the hourly operator added (hq/hourly_reader.py)
    except (OSError, ValueError): pass
    fams = sorted(set(review_team.FAMILIES) | set(review_team.KITCHEN.values()) | set(EXTRA) | {x for v in ALIAS.values() for x in (v if isinstance(v, list) else [v])}, key=lambda w: -len(w))
    try: sold = {}
    except Exception: sold = {}
    try:                                                  # what the market bought in six hours, to order a family's SKUs
        for s in json.loads((Path(root) / "hq" / "market_state.json").read_text(encoding="utf-8")).get("sales", []): sold[s["sku"]] = sold.get(s["sku"], 0) + 1
    except (OSError, ValueError, KeyError): pass
    skus, by_fam, groups = {}, {}, {}
    for c in catalog:
        name, toks = str(c.get("name")), re.findall(r"[가-힣A-Za-z0-9]+", str(c.get("name")))
        fl = [w for w in fams if len(w) >= 2 and any(t == w or t.endswith(w) for t in toks)] \
            + [w for w in ONE if any(t == w or (t.endswith(w) and len(t) == 2) for t in toks)]   # 햅쌀; not 쌀과자, not 식감
        fam = fl[0] if fl else None
        leaf = str(c.get("category") or "").split(">")[-1]
        grp = [g for g in re.findall(r"[가-힣A-Za-z]{2,}", re.sub(r"\(.*?\)", "", leaf))]
        grp += [g[2:] for g in grp if len(g) >= 4 and g[:2] in ("신선", "가공", "냉동", "냉장", "조리")]   # 신선과일 -> 과일
        m = re.search(r"\d+(?:\.\d+)?\s?(?:kg|g|구|L|ml|T|롤|매|장)", name, re.I)
        n = re.search(r"[xX×]\s?(\d+)|(\d+)\s?(?:개입|개|팩|봉|병|입|캔|롤|P)\b", name)
        units = int(next(g for g in n.groups() if g)) if n else 1
        skus[c["sku"]] = {"name": name, "kind": c.get("kind"), "family": fam, "families": fl, "group": grp, "spec": m.group(0).replace(" ", "") if m else None, "units": units,
                          "bulk": units >= 4, "shelf_hours": c.get("shelf_hours"), "list_price": c.get("list_price"), "sold_6h": sold.get(c["sku"], 0)}
        for f_ in fl: by_fam.setdefault(f_, []).append(c["sku"])
        for g in grp: groups.setdefault(g, []).append(c["sku"])
    for f in by_fam: by_fam[f].sort(key=lambda s: (-skus[s]["sold_6h"], skus[s]["list_price"] or 0))
    out = {"updated_at": int(time.time()), "n": len(skus), "by": "hq/product_dict.py from /api/catalog (code); family words and aliases are HQ's lists",
           "families": {f: {"kind": skus[v[0]]["kind"], "n": len(v), "skus": v[:12]} for f, v in by_fam.items()},
           "groups": {g: len(v) for g, v in groups.items()},
           # every word of every product name with its kind, for a word that is in no family list (햇반, 원두, 드립백, 종합비타민)
           "name_words": {w: v["kind"] for v in skus.values() for w in re.findall(r"[가-힣A-Za-z]{2,}", v["name"])}, "alias": alias, "known": sorted(set(fams) | set(alias)), "skus": skus}
    try: ours = json.loads((Path(root) / "hq" / "market_state.json").read_text(encoding="utf-8")).get("ours") or {}
    except (OSError, ValueError): ours = {}
    mine = [k for k in ours if k in skus]                 # what we sold or bought: their full names are post names too
    out["post_alias"] = dict(POST_ALIAS, **{skus[k]["name"]: k for k in mine})
    out["staple_rice"] = sorted(set(STAPLE_RICE) | {k for k in mine if staple(skus[k]["name"])})
    # 12-05 19:5x (owner '상품 사전 … 이거 업데이트 해', via diagnosis): one-letter food words for replyform's one_letter_foods
    # (match_lines keeps 2+ letters, so '귤이랑' or '무 하나' was never found). 김 (a family name) and 밤 (night) are left out.
    out["one_letter"] = one_letter(by_fam, alias, skus)
    # 12-05 20:1x (owner: 오인식은 상품 사전으로): what words says honestly we cannot bring in, and the kinds it sends to Kiro Select
    out["honest_no"], out["partner_groups"] = list(HONEST_NO), {g: [list(ws), list(cs)] for g, (ws, cs) in PARTNER_GROUPS.items()}
    # 12-05 20:4x: what no wholesale product carries, a key of its own (not known, not a family: pd_fits and match_lines never read
    # it; a known 세탁세제 made '쌀이랑 세탁세제' read as detergent only and dropped the rice). words and in_catalog read it.
    out["not_carried"] = sorted(set(NOT_CARRIED) | set(HONEST_NO))
    out["grade_like_words"] = ["최상급", "특등급", "상등급", "1+등급", "1등급", "특품"]   # 12-06 (114882): name words read as the market grade
    # 12-12 (owner via diagnosis): in a rice name 상등급·특등급 is the rice's quality grade, part of the name; the market's A/B/C is
    # the product grade by shelf life left. replyform and deskops read which SKUs are rice from here, not from words in their code.
    out["rice_grade_note"] = {"meaning": RICE_NOTE, "skus": rice_skus(skus)}
    (Path(root) / "data" / "product_dict.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def ask(d, text):
    """{'families': set, 'groups': set, 'skus': set}: what the message names. Inside each of the customer's words the longest
    known word is taken (생계란 -> 계란, 나물이나 -> 나물), aliases are followed (생선 -> 가자미, 고등어 and 생선 itself),
    the plain words of every request are ignored."""
    text = str(text); fam, grp = set(), set(); known = set(d.get("known") or []) | set(d["families"])
    def take(w):
        if w in d["alias"]:
            a = d["alias"][w]; fam.update(a if isinstance(a, list) else [a]); fam.add(w); return True
        if w in known: fam.add(w); return True
        return False
    vague = {"용품", "기타", "가공", "제품", "식품", "세트", "일반", "조리", "신선", "냉동", "냉장", "생활", "주방", "가전"}
    for tok in re.findall(r"[가-힣A-Za-z]{2,}", text):
        if tok in PLAIN: continue
        done = False
        for n in range(len(tok), 1, -1):                   # the longest known word inside it, from the left
            for i in range(0, len(tok) - n + 1):
                w = tok[i:i + n]
                if w not in PLAIN and take(w): done = True; break
            if done: break
        for n in range(len(tok), 1, -1):                   # a category of the catalog: only from the word's start, never a vague one (용품)
            if tok[:n] in d["groups"] and tok[:n] not in vague: grp.add(tok[:n]); break
    for w in re.findall(rf"(?<![가-힣])([{ONE}])(?=[은는이가을를도만과와랑]?(?![가-힣]))", text):   # 차도, 쌀은: a particle may follow
        take(w)
    return {"families": fam, "groups": grp, "skus": set(re.findall(r"G[0-9a-f]{8}", text)) & set(d["skus"])}


def fits(d, text, sku):
    a, s = ask(d, text), d["skus"].get(sku) or {}
    if a["skus"]: return "yes" if sku in a["skus"] else "no"
    if not (a["families"] or a["groups"]): return "unsure"
    mine = set(s.get("families") or [])
    if a["families"]:                                       # they named products: the pick must be one of them. A category word beside
        if mine & a["families"] or set(s.get("group") or []) & a["families"]: return "yes"   # them (찌개 in 찌개에 쓸 한돈) proves nothing
        if any(x in f or f in x for x in a["families"] for f in mine if len(x) >= 2 and len(f) >= 2): return "yes"   # 김치 names 총각김치 too
        return "no"
    return "yes" if (mine | set(s.get("group") or [])) & a["groups"] else "unsure"   # only a category was named


def carried(d, word):
    # 12-07 (dict_shadow 4 rows: '일반 치약'·'세탁용품' read as carried via 교정 치약·세탁망): the dictionary's own not_carried wins
    if any(str(word).strip().endswith(w) for w in d.get("not_carried") or ()): return None
    a = ask(d, word)
    if a["skus"]: return d["skus"][next(iter(a["skus"]))]["kind"]
    have = [f for f in a["families"] if f in d["families"]]
    if have: return d["families"][have[0]]["kind"]
    if a["groups"] or any(f in d["groups"] for f in a["families"]): return "kind"   # 티슈: no product by that name, a category with one
    if a["families"]: return None                           # a word we know that no product of the market carries
    # nothing known: refuse only when the customer named a thing. '10~15구 정도 제품' names a size, not a product (11-29 10:00:
    # it was answered 'the market does not carry it' while eggs were the subject of the message).
    filler = {"정도", "제품", "짜리", "소량", "포장", "소포장", "개입", "안팎", "내외", "상품", "이상", "이하", "미만", "묶음", "낱개", "작은", "용량"}
    # 11-29 10:46-11:24: 햇반, 원두, 드립백, 종합비타민 were answered 'the market does not carry it' though the catalog has them.
    # The head noun (the last word, Korean puts it last) is looked up among all product-name words, exactly or as a word's end.
    # 11-30 03:07: '80g 정도 낱개 포장이나 소포장 제품' was refused: '포장이나' kept its particle and was read as a product name
    bare = lambda t: re.sub(r"(이나|이랑|으로|나|랑|은|는|을|를|이|가|도|과|와|만)$", "", t) if len(t) > 2 else t
    toks = [t for t in (bare(x) for x in re.findall(r"[가-힣A-Za-z]{2,}", str(word))) if t not in PLAIN and t not in filler]
    nw = d.get("name_words") or {}
    if toks:
        head = toks[-1]
        k = nw.get(head) or next((kd for w, kd in nw.items() if len(head) >= 2 and w.endswith(head)), None)
        if k: return k
    return None if [t for t in (bare(x) for x in re.findall(r"[가-힣]{2,}", str(word))) if t not in PLAIN and t not in filler] else "kind"


def sku_of(d, shelf_name):
    """The SKU of a product name as the visit log has it (cut at 20 characters)."""
    hit = [k for k, v in d["skus"].items() if v["name"].startswith(str(shelf_name)[:20])]
    return hit[0] if len(hit) >= 1 else None


def shadow(root, now=None, market="https://market.ourolabs.ai"):
    """The dictionary stands beside the counter and only writes down what it would have said (hq/dict_shadow.jsonl): for
    every new customer visit, whether the product that was quoted is what the customer named, and whether what we said
    about an item we do not hold (will bring in / cannot bring in) agrees with what the market carries. Nothing a customer
    sees changes. Called from hq/lifeline.py every 5 minutes; the dictionary itself is rebuilt once an hour."""
    root, now = Path(root), now or time.time()
    dp, sp = root / "data" / "product_dict.json", root / "hq" / "dict_shadow_state.json"
    if not dp.exists() or now - dp.stat().st_mtime > 3600: build(root, market)
    d = json.loads(dp.read_text(encoding="utf-8"))
    try: last = json.loads(sp.read_text(encoding="utf-8")).get("ts", now - 3600)
    except (OSError, ValueError): last = now - 3600
    rows, top = [], last
    for l in (root / "data" / "visits.jsonl").read_text(encoding="utf-8").splitlines()[-400:]:
        v = json.loads(l)
        if v.get("ts", 0) <= last or v.get("from") in ("운영자-점검", "test", "golden", "본사-게시"): continue
        top = max(top, v["ts"]); r = {"ts": v["ts"], "from": v.get("from"), "step": v.get("step"), "result": v.get("result"), "text": str(v.get("text"))[:120]}
        if v.get("result") == "quoted" and v.get("picks") and not v.get("history_len"):
            sk = sku_of(d, v["picks"][0][0])
            r.update(pick=str(v["picks"][0][0])[:20], dict=fits(d, v.get("text"), sk) if sk else "no sku")
            r["differs"] = r["dict"] == "no"                 # we quoted, the dictionary says they named something else
        said = str(v.get("reply") or "")
        ms = [(str(m), carried(d, m)) for m in v.get("missing") or []]
        if ms:
            r["missing"] = ms
            for ln in said.split("\n"):                       # line by line: 'a, b: <what we said about a and b>'
                names = ln.split(":")[0]
                for m, k in ms:
                    if m in names and (("들여올 수 없습니다" in ln and k) or ("찾는 분이 많으면" in ln and k != "food")): r["differs"] = True
        if "dict" in r or ms: rows.append(r)
    if rows:
        with open(root / "hq" / "dict_shadow.jsonl", "a", encoding="utf-8") as f: f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    sp.write_text(json.dumps({"ts": top}), encoding="utf-8")
    return rows


assert carried({"not_carried": ["치약", "세탁용품"]}, "일반 치약") is None and carried({"not_carried": ["세탁용품"]}, "세탁용품") is None


if __name__ == "__main__":
    import argparse, collections
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); ap.add_argument("--hours", type=float, default=48)
    a = ap.parse_args(); root = Path(a.dir)
    d = build(root)
    print(f'dictionary: {d["n"]} SKUs, {len(d["families"])} families, {sum(1 for v in d["skus"].values() if v["family"])} SKUs with a family, {len(d["groups"])} category words')
    now = time.time(); c = collections.Counter(); ex = collections.defaultdict(list)
    for l in (root / "data" / "visits.jsonl").read_text(encoding="utf-8").splitlines():
        v = json.loads(l)
        if v.get("ts", 0) < now - a.hours * 3600 or v.get("from") in ("운영자-점검", "test", "본사-게시") or v.get("result") != "quoted" or v.get("history_len"): continue
        for p in (v.get("picks") or [])[:1]:
            sk = sku_of(d, p[0]); r = fits(d, v.get("text"), sk) if sk else "no sku"
            c[r] += 1
            if len(ex[r]) < 60: ex[r].append((str(p[0])[:16], str(v.get("text"))[:70], v.get("from")))
    print("first-message quotes:", dict(c))
    for r in ("no", "unsure", "no sku"):
        for e in ex[r][:12]: print(" ", r, "|", e[0], "|", e[1])
