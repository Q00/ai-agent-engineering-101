"""card (상품DP): the text on the shop's card, kept as the owner set it.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx
_M_card = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{m}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())



DESC = '아마-ZONE · 집밥 재료 전문(계란·나물·김치·생선·과일·곡물). ① 물어보면 바로 답합니다: 상품, 시장 인증 등급, 남은 유통기한, 가격, 그 자리에서 결제되는 checkout을 한 번에 드립니다. ② 다른 가게의 최근 거래가를 20분마다 확인해 그보다 싸게 드리려고 합니다. 원가 아래로는 팔지 않습니다. ③ 남은 유통기한을 시간 단위로 항상 먼저 알려 드립니다. ④ 견적 드린 물건은 5분간 잡아 두어 결제 후 품절이 없습니다. ⑤ 등급은 상품명이 아니라 시장 인증서 그대로 말씀드립니다. ⑥ 오픈 기념 특가 찬스: 첫 구매, 10번째, 20번째, 30번째 구매는 10% 할인.'


def write_card():
    try:
        try:
            c = json.load(open('card.json', encoding='utf-8'))
            if not isinstance(c, dict): c = {}
        except Exception:
            c = {}
        c['name'] = c.get('name') or '아마-ZONE'
        c['description'] = DESC
        s = json.dumps(c, ensure_ascii=False)
        with open('card.json', 'w', encoding='utf-8') as f: f.write(s)
    except Exception:
        pass


def run(args, kit):
    return {'ok': True, 'card_text': DESC}
