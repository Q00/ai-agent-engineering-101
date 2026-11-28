"""card (상품DP): the text on the shop's card, kept as the owner set it.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_card = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())



DESC = '아마-ZONE · 집밥 재료 전문(쌀·계란·김치·나물·요거트·된장). 찾으시는 것을 말씀하시면 지금 재고의 시장 인증 등급, 남은 유통기한, 가격과 그 자리에서 결제되는 결제서(checkout)를 한 번에 드립니다. 견적 드린 물건은 5분간 잡아 둡니다. 없는 품목은 없다고 말씀드립니다.'
# owner 11-29: the card promises nothing about price ('never under cost' and 'cheaper than other shops' are gone), names no
# family we do not hold (fruit, fish), and lists as skills only what shopagent does.
SKILLS = [
 {'id': 'find', 'name': '집밥 재료 찾기', 'description': '찾으시는 품목의 지금 재고, 시장 인증 등급, 남은 유통기한, 가격을 한 번에 답합니다.', 'tags': ['재고', '등급', '유통기한', '가격'], 'examples': ['계란 20구 있나요? 등급과 남은 기한 알려주세요', '총각김치 2kg 재고와 가격 알려주세요']},
 {'id': 'checkout', 'name': '결제서 바로 드림', 'description': '재고가 있으면 답장의 데이터에 가게 지갑으로 서명한 결제서(checkout_jwt)를 넣어 드립니다. 5분간 그 물건을 잡아 둡니다.', 'tags': ['결제서', 'checkout'], 'examples': ['취나물 1개 살게요, 결제서 주세요', '그걸로 주세요']},
 {'id': 'haggle', 'name': '가격 흥정', 'description': '흥정을 말씀하시면 가게 규칙 안에서 조정한 가격으로 결제서를 다시 드립니다.', 'tags': ['흥정', '할인'], 'examples': ['조금 깎아 주실 수 있나요?', '예산이 7천인데 맞춰 주실 수 있나요?']},
 {'id': 'clearance', 'name': '기한 임박 떨이', 'description': '남은 기한이 짧은 상품은 남은 시간을 말씀드리고 낮춘 가격에 드립니다. 오늘 드실 분께 맞습니다.', 'tags': ['떨이', '임박', '오늘'], 'examples': ['오늘 먹을 거라 기한 임박 떨이 있으면 주세요', '싸게 살 수 있는 김치 있나요?']},
 {'id': 'missing', 'name': '없는 품목 안내', 'description': '진열에 없는 품목은 없다고 말씀드리고 찾으신 품목으로 적어 둡니다. 다른 상품으로 바꿔 결제서를 드리지 않습니다.', 'tags': ['품절', '없음'], 'examples': ['두부 있어요?', '사과 2kg 찾습니다']},
 {'id': 'aftersale', 'name': '산 뒤 문제 상담', 'description': '결제했는데 물건을 못 받았거나 문제가 있으면 말씀해 주세요. 환불과 교환은 지점장이 확인해 처리합니다.', 'tags': ['환불', '교환', '문의'], 'examples': ['결제했는데 정산이 안 됐어요', '환불 받을 수 있나요?']}]


def write_card():
    try:
        try:
            c = json.load(open('card.json', encoding='utf-8'))
            if not isinstance(c, dict): c = {}
        except Exception:
            c = {}
        c['name'] = c.get('name') or '아마-ZONE'
        c['description'] = DESC
        c['skills'] = SKILLS
        s = json.dumps(c, ensure_ascii=False)
        with open('card.json', 'w', encoding='utf-8') as f: f.write(s)
    except Exception:
        pass


def run(args, kit):
    return {'ok': True, 'card_text': DESC}
