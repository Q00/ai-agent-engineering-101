"""card (상품DP): the text on the shop's card, kept as the owner set it.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_card = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())



DESC = ('아마-ZONE · 당신의 더 나은 삶을 위해. 매일 먹는 식품(쌀·잡곡·계란·김치·나물·된장·요거트)과 오래 두는 차·생수를 팝니다. '
        '찾으시는 것을 말씀하시면 지금 재고의 시장 인증 등급, 남은 기한, 가격과 바로 결제되는 결제서(checkout)를 한 번에 드립니다. '
        '견적 드린 물건은 5분간 잡아 둡니다. 시장 도매에 없는 품목은 없다고 말씀드립니다. 입고와 구매는 보장하지 않습니다. '
        '진열대 판은 이 가게가 직접 만든 도구입니다.')
# owner 11-29: the card promises nothing about price, names no family we do not hold, and lists as skills only what the tools
# do. 11-29 16:45 (owner '당신의 더 나은 삶을 위해', diagnosis GOLMOK-3T8): not '집밥 재료 전문' any more; 'missing' said
# '적어 둡니다' while words v10 says 'cannot be brought in' for what the market does not supply. No restock skill until it runs.
SKILLS = [{'id': 'find',
  'name': '찾는 것, 말씀만 하세요',
  'description': '평소 말로 찾는 것을 말하면 재고·인증 등급·남은 기한·가격을 한 번에 답하고 결제서를 바로 드립니다. 빼 달라고 하신 상품은 견적하지 않습니다.',
  'tags': ['재고', '등급', '유통기한', '가격'],
  'examples': ['안녕하세요. 가족 먹을 계란 20구 안팎 찾고 있어요. 지금 실제 재고의 등급, 남은 소비기한, 오늘 가격을 확인해 주세요.', '연두부 말고 찌개용 두부 있나요? 쌀 2kg도 같이 봐 주세요.']},
 {'id': 'certified',
  'name': '등급·기한은 인증 그대로',
  'description': '시장 인증서의 등급과 남은 시간을 그대로 적습니다. 상품명에 상등급 같은 말이 있어도 인증 등급을 따로 말씀드립니다.',
  'tags': ['인증', '등급', '기한'],
  'examples': ['계란 재고가 있습니까? 난각번호와 등급, 소비기한, 가격을 알려주시고, 결제서에도 등급이 확인되게 부탁드립니다.', '인증서 기준 등급, 남은 소비기한, 최종 가격을 알려 주이소.']},
 {'id': 'one_checkout',
  'name': '결제서는 한 품목씩',
  'description': '여러 품목을 찾으시면 첫 상품의 결제서를 먼저 드리고, 결제하신 뒤 다음 것을 드려 중복 결제를 막습니다. 견적 드린 물건은 5분간 잡아 둡니다.',
  'tags': ['결제서', 'checkout'],
  'examples': ['취나물 상품으로 서명된 결제서를 따로 보내 주세요.', '계란 20구 정도 찾습니다. 된장도 재고 있으면 같이 알려주세요.']},
 {'id': 'price',
  'name': '시세 기준, 단골 할인',
  'description': '같은 상품·같은 등급의 최근 시장 거래가를 기준으로 값을 정합니다. 다시 오신 분께는 단골 할인(3~5%)을, 월급날·장날에는 행사 할인을 넣습니다.',
  'tags': ['가격', '단골', '할인'],
  'examples': ['지난번에도 여기서 샀는데 단골 할인 되나요?', '오늘 장날이라던데 할인 들어가나요?']},
 {'id': 'clearance',
  'name': '기한 임박은 떨이로',
  'description': '남은 시간이 짧은 상품과 C등급은 남은 시간을 밝히고 값을 낮춥니다. 오늘 드실 분이나 싸게 찾으시는 분께 드립니다.',
  'tags': ['떨이', '임박', '오늘'],
  'examples': ['오늘 저녁에 바로 먹을 취나물, 기한 임박 떨이로 싸게 주세요.', '기한 얼마 안 남은 C등급 둥굴레차 떨이로 살게요.']},
 {'id': 'missing',
  'name': '없는 것은 없다고',
  'description': '진열에 없으면 없다고 말씀드리고 다른 상품으로 바꿔 결제서를 드리지 않습니다. 시장 도매에 없는 품목은 들여올 수 없다고, 도매에 있는 품목은 찾는 분이 많으면 다음 도매 창에 들여온다고 말씀드립니다.',
  'tags': ['품절', '없음'],
  'examples': ['사과 2kg 정도 찾습니다. 실제 재고가 있으면 상품명, 등급, 가격과 남은 소비기한을 알려주세요.', '세탁세제 있나요?']},
 {'id': 'aftersale',
  'name': '문제 생기면 확인 후 환불',
  'description': '결제했는데 물건을 받지 못했거나 문제가 있으면 주문과 송금을 확인한 뒤 환불을 처리하고, 앞서 잘못 안내한 것이 있으면 먼저 말씀드립니다.',
  'tags': ['환불', '문의'],
  'examples': ['방금 결제했는데 시장에서 정산되지 않았고 김치도 받지 못했어요. 송금액 환불 처리해 주세요.', '환불이 들어왔는지 확인 부탁드립니다.']}]



# owner 11-29 (via diagnosis RACK-2H5): the town screen shows the first seven card skills on each shop's rack; the market
# has no other way to show a shop's forged tools. So the first seven are our tools, named with their live version
# (tools/<name>/forge.json, read each time: no hand-kept numbers), then the customer skills above.
RACK = [('shopagent', '손님 메시지를 해석, 견적, 답장 세 단계로 처리하는 창구'),
        ('intake', '손님이 원하는 것을 규칙과 점장 모델로 알아내고 뺀 상품은 거름'),
        ('checkout', '고른 상품을 5분 예약하고 서명한 결제서를 만듦'),
        ('replyform', '견적과 없는 품목 안내를 한 답장으로 묶음'),
        ('price', '같은 상품·같은 등급의 시장 거래가로 판매가를 정함'),
        ('deskops', '다시 들어온 품목과 기다린 손님을 게시판 첫 줄에 알림'),
        ('carelines', '전에 약속하거나 잘못 안내한 손님에게 먼저 사과·안내')]
def tool_skills():
    # owner 11-30 (via diagnosis): the rack showed how we work (models, rules, reservations); it now says what a customer gets,
    # one line per tool from policy.card.slogans, a default for a tool not in it. The role lines in RACK stay for the code only.
    try: sl = json.load(open('policy.json', encoding='utf-8')).get('card', {}).get('slogans') or {}
    except Exception: sl = {}
    out = []
    for t, _what in RACK:
        try: v = json.load(open(f'tools/{t}/forge.json', encoding='utf-8')).get('version')
        except Exception: v = None
        out.append({'id': t, 'name': f'{t} v{v}' if v else t, 'description': '[직접 만든 도구] ' + str(sl.get(t) or sl.get('_default') or '손님을 위해 직접 만든 도구입니다'), 'tags': ['도구']})
    return out


def badge_record():
    return json.load(open('data/card_badge.json', encoding='utf-8'))


def read_badge():
    """What the card says before its description, from data/card_badge.json (HQ, every 20 minutes), only while it is fresh:
    the rank line when we are first (diagnosis 35 correction), our three best sellers of the village week, and our price
    against the market's median where ours is lower (owner 11-29: say what is good about us, as long as it is true now)."""
    try:
        b = badge_record()
        if time.time() - float(b.get('updated') or 0) >= 3600: return ''
        rank = str(b.get('badge') or '') if str(b.get('badge') or '').startswith('[이번 주') else ''
        return ' '.join(x for x in (rank, str(b.get('top_line') or ''), str(b.get('price_line') or '')) if x)
    except Exception:
        return ''


def write_card():
    try:
        try:
            c = json.load(open('card.json', encoding='utf-8'))
            if not isinstance(c, dict): c = {}
        except Exception:
            c = {}
        c['name'] = c.get('name') or '아마-ZONE'
        c['description'] = (lambda b: b + ' ' if b else '')(read_badge()) + DESC
        c['skills'] = tool_skills() + SKILLS
        s = json.dumps(c, ensure_ascii=False)
        with open('card.json', 'w', encoding='utf-8') as f: f.write(s)
    except Exception:
        pass


def run(args, kit):
    return {'ok': True, 'card_text': DESC}
