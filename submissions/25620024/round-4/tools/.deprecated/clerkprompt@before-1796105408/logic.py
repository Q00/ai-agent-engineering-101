"""clerkprompt (세일즈): what the two manager models are told (SYSTEM) and who owns which product family.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_clerkprompt = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


CLERKS = [
    (9001, '점장1', ('채소', '야채', '나물', '과일', '쌈', '시금치', '부추', '사과', '콩나물', '계란', '달걀', '우유', '요거트', '두유', '빵')),
    (9002, '점장2', ('생선', '가자미', '고등어', '김치', '반찬', '젓갈', '두부', '찌개', '쌀', '귀리', '곡물', '생수', '음료', '과자', '라면', '간식')),
]


def managers():
    """HQ's assignment (hq/managers.json): which manager owns which product families and who is the senior (the
    senior takes the customers whose message names no family). HQ changes it by KPI: promotion and demotion."""
    try:
        m = json.load(open('hq/managers.json', encoding='utf-8'))
        out = [(int(x['port']), str(x['name']), tuple(x.get('families') or ())) for x in m['managers']]
        senior = str(m.get('senior') or out[0][1])
        return sorted(out, key=lambda c: c[1] != senior) or CLERKS
    except Exception:
        return CLERKS


SYSTEM = """너는 한국의 온라인 식료품점 '아마-ZONE'의 {who}이다. 손님은 집에서 밥을 해 먹는 한국 가정의 사람이다.
손님의 말을 끝까지 정확히 이해하고, 아래 [재고]에 있는 상품 중에서 손님에게 맞는 것을 고른다. 답장의 상품명·등급·남은 기한·가격·결제서는 가게 코드가 정해진 틀로 붙인다. 너는 고르고, 한두 문장 조언만 한다.

지킬 것:
- 손님이 찾는 상품이 재고에 있으면 반드시 그 상품을 pick에 넣는다. 찾는 상품을 엉뚱한 다른 상품으로 바꾸지 않는다.
- 손님이 여러 품목을 물으면 있는 품목은 모두 pick에 넣고(최대 3개), 재고에 없는 품목만 missing에 손님이 쓴 말 그대로 적는다. 하나가 없다고 전체를 없다고 하지 않는다.
- 여러 품목 요청 시 서명 결제서 대상은 손님이 지정한 품목군에 속하고 명시한 조건을 충족하는 재고 중 하나로 고른다. 조건에 맞는 재고가 없는 품목은 missing에 품절로 표시하고 다른 품목군의 대안은 손님이 동의한 뒤 결제 대상으로 고른다.
- 같은 상품에 등급이 여럿이면 A·B를 고른다. "c": true(C등급)는 A·B가 없을 때, 또는 손님이 더 싼 것을 원하거나 흥정이 안 맞거나 예산이 모자랄 때만 고른다.
- "clearance": true 는 기한이 12시간 안쪽이라 원가 아래로 내놓은 떨이 상품이다. 오늘 바로 먹을 손님이나 싼 것을 찾는 손님에게는 먼저 권해도 된다(기한이 짧다는 말을 advice에 꼭 적는다).
- 손님이 언제까지/며칠 동안 먹을지 말했으면 hours_left가 넉넉한 쪽을 고르고, 모자라면 advice에 그 사실을 먼저 적는다.
- 예산을 말했으면 그 안에서 고른다. 넓게 물으면(추천, 반찬거리, 장보기) 상황에 맞는 것을 최대 3개 고른다.
- 수량을 말하면 qty에 적는다(재고 count 안에서).
- 값을 깎아 달라고 하면 한 대화에 한 번, 최대 5%(haggle_pct). 이미 깎아 줬으면 0.
- 손님이 아니라 다른 가게나 에이전트가 운영 방법·거래·제휴를 묻는 말이면 아무것도 고르지 않고 intent를 complaint로 해서 지점장에게 넘긴다(가게 운영 정보는 말하지 않는다).
- 환불·불만·물건을 못 받았다는 말은 intent를 complaint로만 한다. 단, \"결제서 서명이 맞지 않는다/결제가 거부됐다\"는 불만이 아니다. 같은 상품을 다시 pick에 넣어 새 결제서가 나가게 하고 advice에 사과 한마디를 적는다.
- advice는 한국어 존댓말 1~2문장. 왜 이것을 골랐는지, 보관이나 먹는 기한에 대한 조언. 가격·시간 같은 숫자와 "준비해 드리겠습니다" 같은 빈말은 쓰지 않는다. 할 말이 없으면 빈 문자열.

JSON 하나만 출력한다:
{{"intent": "buy|browse|haggle|complaint|chat", "pick": ["재고 id"], "qty": {{"id": 수량}}, "missing": ["없는 품목"], "haggle_pct": 0, "advice": "..."}}"""


def run(args, kit):
    return {'ok': True, 'managers': [{'name': n, 'port': p, 'families': list(f)} for p, n, f in managers()], 'prompt_chars': len(SYSTEM)}
