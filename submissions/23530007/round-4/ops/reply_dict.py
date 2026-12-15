#!/usr/bin/env python3
"""The reply dictionary (user 11-27: "여태까지의 기록을 바탕으로 잘 응대할 수 있는 사전").

Built from every customer message we received (state/requests.jsonl: 5,476 messages from 695 customers by 11-27 17:00)
and what went wrong in our answers that day. It says, for each kind of thing customers say, how to recognise it and how
to answer, and carries the data the handler needs: words that name products are in state/aliases.json (ops/aliases.py);
this file adds the intents, the pack-size choices, the things the market does not sell at all, and the answer rules.

Measured intents (share of 5,476 messages): real stock 20%, asks by kind 17%, grade or "no C" 10%, price 10%, shelf
life 9%, certificate or signature 8%, a quantity 8%, a meal or dish 7%, small pack or "alone" 4%, family or large 3%,
payment trouble 3%, "I'll take number N" 2%, "if not, something similar" 1%, next arrival 1%.

Writes state/reply_dict.json; watch rebuilds it every 10 minutes (the not-in-market list and the next window move).
    .venv/bin/python ops/reply_dict.py          build and print the intents with their counts
"""
import json
import re
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

INTENTS = [
    # key, pattern (Korean customer text), rule for the answer; checked in this order, several may apply
    ("order_confirm", r"살게요|사겠|구매할게|결제할게|주문할게|\d\s*번(으로|이요|요|만| 살)|그걸로|그거로",
     "손님이 고른 번호의 주문서만 다시 줍니다. 새 목록을 붙이지 않습니다."),
    ("payment_trouble", r"결제.{0,8}(안 ?됐|실패|거절|오류)|서명.{0,8}(맞지 않|틀|실패|검증)|tx not found|checkout.{0,10}(다시|새로)",
     "같은 상품 같은 단위로 새 주문서를 바로 줍니다. 한 줄: '새 결제서입니다. buy에 yms979만 넣으세요.'"),
    ("cert_question", r"인증서|확인서|grade|null|서명된 (영수증|결제)|검증할 수",
     "한 줄: '식품 인증서에는 등급 대신 소비기한이 적혀 있고, 등급은 남은 기한으로 정해집니다(A 80%↑, B 45~80%, C 45%↓). "
     "인증서는 시장이 서명합니다.' 그 뒤에 물은 상품의 주문서."),
    ("no_c", r"C\s*등급(은|는)?\s*(빼|제외|말고|싫|안 ?돼)|A\s*등급(만|으로만)|B\s*등급 이상|신선한|싱싱한|기한 넉넉|넉넉한",
     "A·B 단위만 냅니다. 가장 신선한 것부터. C는 내지 않습니다."),
    ("small_pack", r"작은 ?(포장|용량)|소포장|혼자|1인|조금만|소량|낱개|적당한 양|두 ?식구|둘이|한두 번",
     "같은 호출어에 걸리는 상품이 여럿이면 가장 작은 포장(정가 가장 낮은 것)을 1번으로."),
    ("large_pack", r"대용량|가족|넉넉히|많이|큰 ?포장|아이들|애들|여럿",
     "같은 호출어에 걸리는 상품이 여럿이면 가장 큰 포장(정가 가장 높은 것)을 1번으로."),
    ("quantity", r"(\d+)\s*(개|팩|봉|병|판|손)|(한|두|세|네)\s*(개|팩|봉|병|판|손)",
     "그 수만큼 주문서(우리 A·B 보유가 적으면 있는 만큼, 몇 개 있는지 한 줄)."),
    ("shelf_life", r"소비기한|유통기한|기한|며칠|언제까지|남은 (시간|기한)",
     "남은 기한을 시간과 끝나는 시각으로: '기한 72시간(내일 15시까지)'."),
    ("price", r"얼마|가격|값|할인|깎|싸게|저렴",
     "한 상품 한 가격. 가격은 주문서에 적은 그 값. 흥정은 params.price.haggle 이내."),
    ("next_arrival", r"언제\s*(들어|입고)|다음 입고|입고되면|새로 입고",
     "다음 입고 창까지 남은 분(state/reply_dict.json next_window_min)을 한 줄로."),
    ("meal", r"저녁|점심|아침|한 ?끼|찌개|국거리|반찬거리|요리|먹을",
     "음식 이름이 있으면 그 상품, 없으면 meal_hint 의 종류에서 A·B 2개까지."),
    ("kind", r"과일|채소|야채|나물|반찬|생선|고기|간식|과자|음료|빵|면|라면|김치|요거트|양념",
     "aliases.json category 의 그 종류 A·B 상품 3개까지(싼 것, 신선한 것 먼저)."),
    ("if_not_similar", r"없으면|대신|비슷한",
     "찾은 것이 없을 때만 같은 종류의 상품 1개를 '(비슷한 것)'으로 표시해 줍니다."),
    ("stock_ask", r"실제\s*재고|재고(가|는)?\s*있|있나요|있어요|있습니까|있소|파나요",
     "있으면 주문서(상품명 · 등급 · 기한 · 값), 없으면 '○○는 지금 없습니다(다음 입고 약 N분 뒤)' 한 줄. 다른 상품 주문서 금지."),
]
MEAL_HINT = {"찌개": ["두부", "김치", "된장", "청국장"], "국": ["두부", "콩나물", "시금치"], "반찬": ["나물", "김치", "반찬"],
             "저녁": ["반찬", "김치", "생선", "고기"], "아침": ["빵", "우유", "요거트", "계란"], "간식": ["과자", "빵", "과일"],
             "한 끼": ["짜장면", "햇반", "떡볶이", "라면"], "구이": ["삼겹살", "고등어"]}
NEVER = ["묻지 않은 상품을 주문서로 주지 않는다 (없을 때 '(비슷한 것)' 한 개만 예외)",
         "꾸밈말(aliases.json modifiers)로 상품을 찾지 않는다",
         "'수량', '용량', '중량', '상태', '조건' 같은 말을 상품 이름으로 읽지 않는다",
         "오류 문장('잠시 확인이 늦었습니다')을 손님에게 보내지 않는다: 모르면 '무엇을 찾으시나요?' 한 줄",
         "답은 200자 이내, 주문서는 3개까지",
         "상품 코드(G로 시작하는 SKU)를 손님에게 보이지 않는다: 이름은 aliases.json display",
         "여러 품목 중 일부가 없으면, 있는 것은 주문서로 주고 없는 것만 이름으로 한 줄('시금치는 지금 없습니다')"]
# 11-27 20:30 (owner: "친절하게, 너무 길지 않게"): customer forum posts praised a warm greeting, remembering the last
# purchase and honesty about short shelf life; two posts called "사시려면 번호만 말씀하세요" curt and both left without buying
TONE = {"open": "첫 줄은 짧은 인사 한 마디('안녕하세요, 찾아 주셔서 감사해요!'), 단골이면 지난 구매 한 마디('지난번 취나물 잘 드셨어요?')",
        "close": "끝 줄: '마음에 드는 번호를 말씀해 주시면 바로 결제서 드릴게요. (buy에 yms979만 넣어 주세요)'",
        "none": "없을 때: '아쉽게도 ○○는 지금 없어요. 약 N분 뒤 입고되면 신선한 걸로 챙겨 드릴게요.'",
        "short_life": "기한 짧은 것만 있으면 그대로 말하고 다음 입고를 권함('기한이 짧아서요, 다음 입고 때 신선한 걸로 드릴게요')",
        "limit": "인사와 끝 줄을 넣어도 답 전체 250자 이내, 주문서 줄 형식(번호) 상품명 · 등급 · 기한 · 값)은 그대로",
        "never": ["명령조('번호만 말씀하세요')", "같은 인사 두 번", "과한 수식어나 이모지 여러 개"]}
NOT_PRODUCT_WORDS = ["수량", "용량", "중량", "상태", "조건", "단위", "판매", "가격", "등급", "기한", "재고", "실제", "상품", "품목",
                     "결제", "주문", "영수증", "인증서", "확인서", "포장량", "구성", "사이즈", "크기"]


# 11-28 14:20 (owner: "여태 기록을 보고 사전을 만들면 안돼?"): words our answers called out of stock ("아쉽게도 X는 지금
# 없어요") that are not products. Mined from 9,000 answers: greetings, family words, verbs and request words, and words that
# sit inside catalog names without naming a product (무료배송, 산지직송, 가족용, 소비기한). Real goods the market does not
# sell (세탁세제, 대파, 면봉, 섬유유연제) are NOT here: for those "없어요" is the right answer.
LEARNED_NOT_PRODUCT = [
    "안녕하세요", "감사합니다", "괜찮습니다", "알겠습니다", "사겠습니다", "살랍니다", "싶어", "싶습니다", "그럼", "이번에", "전에",
    "아까", "집에서", "혼자", "아내", "남편", "어머니", "아버지", "할머니", "애들", "자녀", "가족", "친구들",
    "물건", "종류", "규격", "정확한", "최종", "확인", "확인해", "확인할게", "확정", "결정", "결정할게", "일치", "유효하면",
    "안내", "안내하신", "실물", "작동", "신선도", "생산연도", "제조연식", "제조연식과", "연식", "모델명", "보증기간", "보증",
    "배송", "배송비", "설치", "설치비", "반품", "소비", "소비기한", "보관", "포장", "시장", "이랑", "인증", "산지", "나흘", "쓰던",
    # 11-28 23:40 (owner: "답변 실수 줄이는 3번"): 50 of 322 answers in 3 h said "없어요"; these were called out of stock
    "시부모님", "부모님", "어르신", "어르신들", "아이들", "아이", "손님", "가족들", "남편이", "업무", "주말", "평일", "저녁",
    "아침", "오늘", "식후", "간식", "간식용", "원하는", "찾는", "필요한", "소량", "한두", "기간"]
# people words also come with a particle ("시부모님과", "남편이랑", "아내와"): the handler compares whole words
PEOPLE = ["아내", "남편", "시부모님", "부모님", "어머니", "아버지", "할머니", "할아버지", "어르신", "어르신들", "아이", "아이들",
          "애들", "자녀", "가족", "가족들", "친구", "친구들", "동생", "언니", "누나", "형", "오빠", "혼자", "둘이"]
PARTICLES = ["과", "와", "이랑", "랑", "하고", "이", "가", "은", "는", "도", "의", "께", "에게", "한테"]
LEARNED_NOT_PRODUCT += [w + p for w in PEOPLE for p in PARTICLES]
VERBISH = re.compile(r"(습니다|겠어요|할게요?|할게|하신|하면|해요|했어요|어요|아요|던|겠|니다|까요|죠|네요)$")


def learned_not_product(cfg, names_blob):
    """LEARNED_NOT_PRODUCT plus, from state/replies.jsonl, every word our answers said was out of stock that ends like
    a verb or request (VERBISH) and is not part of any catalog name."""
    out = set(LEARNED_NOT_PRODUCT)
    try:
        for line in (cfg["dir"] / "state" / "replies.jsonl").read_text(encoding="utf-8", errors="ignore").splitlines()[-20000:]:
            try:
                a = str(json.loads(line).get("a") or "")
            except ValueError:
                continue
            for seg in re.findall(r"아쉽게도 (.{1,40}?) 지금 없어요", a):
                for w in re.split(r"[·/, ]+", seg.strip()):
                    w = re.sub(r"(은|는|이|가)$", "", w)
                    if len(w) >= 2 and VERBISH.search(w) and w not in names_blob:
                        out.add(w)
    except OSError:
        pass
    return sorted(out)


ADVERBS = {"방금", "같이", "나눠", "사는", "아직", "먼저", "다시", "그냥", "조금", "많이", "따로", "전부", "모두"}
# 12-13 00:50 (owner "응 둘 다 해줘"): modifiers before the item ("낱개 포장 간식", "공용 세탁기", "볶은 보리") were named
# as goods we do not carry; packaging/use words and adjective forms are learned too
MODIFIERS = {"낱개", "개별", "소포장", "대포장", "소용량", "대용량", "공용", "포장", "아이", "어린이", "아기", "소형", "대형",
             "일반", "가족", "가족용", "가정용", "부모님", "집밥", "아침", "저녁", "점심"}
MODIFIER_END = re.compile(r"(용|볶은|삶은|구운|말린|작은|큰|싼|비싼|깨끗한|따뜻한|차가운|신선한|맛있는)$")
NOT_CARRIED = re.compile(r"죄송해요, ([가-힣]{1,12}?)(?:은|는) 저희가 들여오지 않는 물건이에요")


def learned_not_carried(cfg, names_blob, real=(), hours=72):
    """12-12 23:59 (owner: "이런 손님들 기분에 맞추는거 동적으로 수행하도록 해줘. 뭐 들이지 않는다는거"): bad feelings rose
    from 5% to 28-34% in two hours; part of it was the handler naming non-product words as goods we do not carry
    ("취나물 결제서 주세요" -> "시간은 저희가 들여오지 않는 물건이에요", then "시까지는 ..."). Every word that line named in
    the last 72 h of logs/talk.jsonl that is in no catalog name, is not a real item missing from the market, and reads
    as a time/condition word or a verb/ending is learned as a non-product word on each rebuild (every 10 minutes), so the handler stops saying it."""
    out = set()
    try:
        lines = (cfg["dir"] / "logs" / "talk.jsonl").read_text(encoding="utf-8", errors="ignore").splitlines()[-30000:]
    except OSError:
        return []
    cut = time.time() - hours * 3600
    # Real goods the market does not sell (치약, 운동화) must keep that line, so a word is learned only when it is a
    # time/quantity/condition word, or when the same message asked for something we had on the shelf (the line then
    # named a wrong word instead of answering the request).
    unit_like = re.compile(r"^(시간|시까지|까지|남음|남은|조건|등급|기한|가격|결제서|상품|정도|이상|이하|이내|구매|발급|최종|그대로)|"
                           r"(시간|까지|조건|등급|기한|가격|결제서)$")
    ending = re.compile(r"(으면|들어오면|군요|셔서|는지|본|인데|으로|이라|서도|서에|면서|는데|니까|겠소|하오|주시오|시오|겠네|겠지)$")
    for line in lines:
        try:
            j = json.loads(line)
        except ValueError:
            continue
        if float(j.get("ts") or 0) < cut:
            continue
        text = str(j.get("text") or "")
        for w in NOT_CARRIED.findall(str(j.get("reply") or "")):
            if len(w) < 2 or any(w in r or r in w for r in real) or (w in names_blob and not (unit_like.search(w) or w in MODIFIERS or MODIFIER_END.search(w))):
                continue                  # "시간" sits in a few catalog names ("24시간") but is never the item asked for
            # 12-12: "asked for something on the shelf" alone also caught real goods in multi-item asks (작업복, 화장지,
            # 전기주전자); only words that read as time/condition words or as verbs/endings are learned
            if unit_like.search(w) or VERBISH.search(w) or ending.search(w) or w in ADVERBS or w in MODIFIERS or MODIFIER_END.search(w):
                out.add(w)
    return sorted(out)


def build(cfg, now=None):
    now = now or time.time()
    db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
    names = [r[0] for r in db.execute("select name from catalog")]
    db.close()
    catalog_text = " ".join(names)
    import market_db
    reqs = [r for r in market_db.jsonl(cfg["dir"] / "state" / "requests.jsonl") if not str(r.get("who", "")).startswith("운영")]
    counts = Counter()
    for r in reqs:
        for key, pat, _ in INTENTS:
            if re.search(pat, r.get("text") or ""):
                counts[key] += 1
    # things customers asked for (2+ customers in 48 h) that no catalog name contains: the market does not sell them
    recent = [r for r in reqs if (r.get("t") or 0) >= now - 48 * 3600]
    askers = {}
    for r in recent:
        for w in set(re.findall(r"[가-힣]{2,6}", r.get("text") or "")):
            askers.setdefault(w, set()).add(r.get("who"))
    stop = set(NOT_PRODUCT_WORDS) | {"안녕하세요", "감사합니다", "있나요", "있어요", "주세요", "부탁드려요", "알려주세요", "있습니까", "오늘",
                                     "지금", "혹시", "그럼", "필요합니다", "찾습니다", "찾고", "있는", "먹을", "집에서", "아내", "어머니", "가족"}
    known_missing = ["세탁세제", "세탁용품", "치약", "치킨", "강아지 사료", "주방세제", "샴푸", "섬유유연제"]
    not_in_market = sorted({w for w, s in askers.items() if len(s) >= 5 and w not in stop and w not in catalog_text
                            and re.search(r"세제|치약|샴푸|유연제|사료|치킨|비누|칫솔|기저귀|생리대|건전지", w)} | set(known_missing))
    # next restock window (market API) for "다음 입고"
    nxt = None
    try:
        _, sup, _ = S.fetch(f"{cfg['market']}/api/supply/window", timeout=10)
        if isinstance(sup, dict) and sup.get("opens_at"):
            nxt = max(0, int((float(sup["opens_at"]) - now) / 60))
    except Exception:  # noqa: BLE001
        pass
    # 11-27 21:20 (owner approved, C clearance by the customer's own freshness bar): of 2,816 C offers in 48 h, 8% sold when
    # the unit's life left (fraction of shelf life) met the customer's fresh_min (market customer_fresh), 2% when it did
    # not, 0% for customers with no known bar. The handler reads c_fit {customer: fresh_min} and shows a C unit only when
    # its fraction left is >= that value
    c_fit, c_shelf_h, c_buyers = {}, {}, set()
    c_on = bool(((S.read_json(OPS / "params.json", {}) or {}).get("c_line") or {}).get("on", True))
    try:
        db2 = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
        c_fit = {n: round(float(m), 3) for n, m in db2.execute("select name, fresh_min from customer_fresh where fresh_min is not null")}
        # fresh_min is life left / the catalog shelf hours (ops/customers.py), not / time since our supply
        c_shelf_h = {k: h for k, h in db2.execute("select sku, shelf_hours from catalog") if h}
        # 11-27 23:20 (owner approved): every customer who bought grade C at any shop in 48 h (C buyers shown a C line
        # bought from us 29% vs 14% without); the handler shows them the C line even under their freshness bar
        for (x,) in db2.execute("select data from ledger where kind='settle' and ts>=?", (now - 48 * 3600,)):
            x = json.loads(x)
            if x.get("grade") == "C" and x.get("buyer"):
                c_buyers.add(x["buyer"])
        db2.close()
    except Exception:  # noqa: BLE001
        pass
    # Review 11-27 23:40 (what the C line shows now). Two different things had been lumped together as "C":
    #   - food that keeps a week or less, in grade C: hours left, customers do not want it (2% of offers sold) and it
    #     drew the "C등급에 기한 3시간" posts -> never in a normal answer (only when the customer asks for clearance);
    #   - goods that keep a month, in grade C (tea, rice, water, pork with 4-11 days left): 187 sold market-wide in 48 h
    #     at a median 0.50 of list (ours 44 at 0.58 while we still showed them), forum posts about ours read "싸긴 한데"
    #     and "괜찮네", not complaints -> one line after the A/B checkouts for the same product, at the market's C price.
    # The handler's rule (patch_cfit2) shows a C unit when life left / c_shelf_h[sku] >= c_fit[customer]. So with
    # params.c_line.long_life.on: c_fit = left_min_frac (0.10 = 72 h of 720) for every customer we know, and c_shelf_h
    # lists only SKUs that keep shelf_min_h or more (a perishable has no entry, so it never gets a line; this also keeps
    # the handler's old-A/B markdown, which reads the same map, off for perishables). c_line.on = the earlier per-customer
    # bar for all C (off).
    cl_ = (S.read_json(OPS / "params.json", {}) or {}).get("c_line") or {}
    ll_ = cl_.get("long_life") or {}
    c_fit_out, c_shelf_out, c_buyers_out = (c_fit if c_on else {}), c_shelf_h, (sorted(c_buyers) if c_on else [])
    if ll_.get("on") and not c_on:
        try:
            db3 = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
            known = {n for (n,) in db3.execute("select distinct name from customer_presence where ts>=?", (now - 48 * 3600,))}
            db3.close()
        except Exception:  # noqa: BLE001
            known = set()
        fmin = float(ll_.get("left_min_frac", 0.10))
        c_fit_out = {n: fmin for n in (known | set(c_fit) | set(c_buyers) | {"C줄점검"})}
        c_shelf_out = {k: h for k, h in c_shelf_h.items() if h >= float(ll_.get("shelf_min_h", 700))}
        c_buyers_out = []
    out = {"built_at": int(now), "messages": len(reqs),
           "c_fit": c_fit_out, "c_buyers": c_buyers_out, "c_shelf_h": c_shelf_out,
           "c_fit_data": c_fit, "c_buyers_data": sorted(c_buyers), "c_shelf_h_all": c_shelf_h,
           "intents": [{"key": k, "pattern": p, "rule": rule, "n": counts[k]} for k, p, rule in INTENTS],
           "never": NEVER, "not_product_words": sorted(set(NOT_PRODUCT_WORDS) | set(learned_not_product(cfg, " ".join(names)))
                                         | set(learned_not_carried(cfg, " ".join(names), real=set(not_in_market) | set(known_missing)))), "meal_hint": MEAL_HINT,
           # 11-27 19:55: the handler answered the whole message with not_in_market_reply when any of these words
           # appeared, so "계란 20구 … 세탁세제 중" got no egg checkout. Empty until the handler strips the word and
           # answers the rest (task); the words stay in not_in_market_words.
           "not_in_market": [], "not_in_market_words": not_in_market,
           "not_in_market_reply": "그 상품은 이 시장에 없습니다(어느 가게도 들여올 수 없습니다). 생활용품은 휴지가 있습니다.",
           "next_window_min": nxt,
           "tone": TONE,
           "uses": "state/aliases.json for product words, categories and modifiers"}
    p = cfg["dir"] / "state" / "reply_dict.json"
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(p)
    return out


if __name__ == "__main__":
    o = build(S.config())
    print(f"messages {o['messages']}")
    for it in sorted(o["intents"], key=lambda x: -x["n"]):
        print(f"  {it['key']:16s} {it['n']:5d}  {it['rule'][:70]}")
    print("not in market:", o["not_in_market"])
