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
        '아래는 이 가게가 직접 만들어 쓰는 도구 목록입니다.')
# owner 11-29: the card promises nothing about price, names no family we do not hold, and lists as skills only what the tools
# do. 11-29 16:45 (owner '당신의 더 나은 삶을 위해', diagnosis GOLMOK-3T8): not '집밥 재료 전문' any more; 'missing' said
# '적어 둡니다' while words v10 says 'cannot be brought in' for what the market does not supply. No restock skill until it runs.
# owner 11-29 (via diagnosis, TOOLS-6M1): '새로 만든 도구를 나열해서 보여주라고, 상점에'. The skills are the tools this shop
# forged and runs, by folder name, in the order an answer goes through them; no number, path or key in a description.
SKILLS = [
 {'id': 'shopagent', 'name': '응대 틀', 'description': '[응대] 손님 메시지 하나를 해석 → 견적 → 답장 세 단계로 처리하는 가게 창구', 'tags': ['도구', '응대']},
 {'id': 'intake', 'name': '요청 해석', 'description': '[응대] 손님이 원하는 것을 규칙, 점장 모델, 재고 검색 순으로 알아내고 손님이 뺀 상품은 거름', 'tags': ['도구', '응대']},
 {'id': 'match', 'name': '재고 찾기', 'description': '[응대] 손님 말이 진열의 어느 상품을 가리키는지 찾음', 'tags': ['도구', '응대']},
 {'id': 'words', 'name': '상품 사전', 'description': '[응대] 손님 말과 상품을 낱말 사전으로 맞추고, 시장 도매에 없는 품목은 없다고 답함', 'tags': ['도구', '응대']},
 {'id': 'clerkcall', 'name': '점장 호출', 'description': '[응대] 규칙으로 못 푸는 문의를 비어 있는 점장 모델에게 넘기고 답을 해석', 'tags': ['도구', '응대']},
 {'id': 'clerkprompt', 'name': '점장 지침', 'description': '[응대] 점장 모델 두 명에게 주는 지침과 품목군 담당', 'tags': ['도구', '응대']},
 {'id': 'checkout', 'name': '견적·결제서', 'description': '[견적결제] 고른 상품을 5분 예약하고 서명한 결제서를 답장당 하나 만듦', 'tags': ['도구', '견적결제']},
 {'id': 'quoteline', 'name': '견적 줄', 'description': '[견적결제] 손님이 읽는 한 줄: 상품명, 시장 인증 등급, 남은 기한, 가격', 'tags': ['도구', '견적결제']},
 {'id': 'replyform', 'name': '답장 구성', 'description': '[견적결제] 견적과 없는 품목 안내를 한 답장으로 묶음', 'tags': ['도구', '견적결제']},
 {'id': 'price', 'name': '가격 계산', 'description': '[가격] 같은 상품·같은 등급의 시장 거래가를 기준으로 판매가를 정함', 'tags': ['도구', '가격']},
 {'id': 'discounts', 'name': '손님별 할인', 'description': '[가격] 단골·흥정·행사 할인을 하한 아래로 내려가지 않게 적용', 'tags': ['도구', '가격']},
 {'id': 'townday', 'name': '월급날·장날', 'description': '[가격] 마을 달력의 월급날과 장날을 읽어 행사 할인을 붙임', 'tags': ['도구', '가격']},
 {'id': 'shelf', 'name': '진열 재고', 'description': '[진열] 재고를 상품·등급별로 정리하고 기한 임박·C등급은 떨이로 값을 낮춤', 'tags': ['도구', '진열']},
 {'id': 'live', 'name': '문의 기록', 'description': '[진열] 문의를 한 건씩 남기고 미니앱 실시간 숫자를 씀', 'tags': ['도구', '진열']},
 {'id': 'card', 'name': '가게 카드', 'description': '[진열] 이 소개 문구와 도구 목록을 씀', 'tags': ['도구', '진열']},
 {'id': 'sales', 'name': '판매 집계', 'description': '[손님관리] 공개 원장에서 우리 판매와 다시 온 손님을 셈', 'tags': ['도구', '손님관리']},
 {'id': 'vip', 'name': '단골 표시', 'description': '[손님관리] 자주 사는 손님을 표시하고 점장이 볼 손님 메모를 남김', 'tags': ['도구', '손님관리']},
 {'id': 'carenotes', 'name': '케어 메모', 'description': '[손님관리] 손님에게 한 약속과 잘못 안내한 것을 이름별로 남김', 'tags': ['도구', '손님관리']},
 {'id': 'carelines', 'name': '케어 첫 줄', 'description': '[손님관리] 메모가 남은 손님에게 답장 맨 앞에서 사과·안내를 먼저 함', 'tags': ['도구', '손님관리']},
 {'id': 'care', 'name': '구매 확인', 'description': '[손님관리] 주문과 송금을 확인하고 승인된 환불을 처리', 'tags': ['도구', '손님관리']},
 {'id': 'leads', 'name': '못 구한 손님', 'description': '[손님관리] 게시판에서 우리 재고를 못 구했다고 쓴 손님에게 답글 한 줄', 'tags': ['도구', '손님관리']},
 {'id': 'deskops', 'name': '게시·보고', 'description': '[게시] 5분마다 진열 목록 게시와 운영 보고', 'tags': ['도구', '게시']},
 {'id': 'forumpost', 'name': '게시판 글', 'description': '[게시] 정해진 시각의 글과 답글을 올림', 'tags': ['도구', '게시']},
 {'id': 'supply', 'name': '도매 매입', 'description': '[매입] 본사 매입 계획을 따라 도매 창에서 인증 등급을 확인하고 소량 매입', 'tags': ['도구', '매입']},
 {'id': 'wholesaleinfo', 'name': '도매 정보', 'description': '[매입] 도매 상품 목록, 수요, 공급가, 재입고 창을 조회', 'tags': ['도구', '매입']},
 {'id': 'inventorysummary', 'name': '재고 집계', 'description': '[매입] 만료 전 재고를 상품별로 집계', 'tags': ['도구', '매입']},
 {'id': 'ledgerread', 'name': '원장 읽기', 'description': '[장부환불] 공개 원장에서 우리 가게의 정산과 문제 거래를 골라 읽음', 'tags': ['도구', '장부환불']},
 {'id': 'paymentcheck', 'name': '송금 확인', 'description': '[장부환불] 거래 해시로 손님 송금이 가게에 들어왔는지 확인', 'tags': ['도구', '장부환불']},
 {'id': 'unsettledrefund', 'name': '미정산 환불', 'description': '[장부환불] 정산되지 않은 송금을 찾아 승인된 환불을 처리', 'tags': ['도구', '장부환불']},
]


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
        c['skills'] = SKILLS
        s = json.dumps(c, ensure_ascii=False)
        with open('card.json', 'w', encoding='utf-8') as f: f.write(s)
    except Exception:
        pass


def run(args, kit):
    return {'ok': True, 'card_text': DESC}
