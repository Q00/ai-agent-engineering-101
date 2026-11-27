import time
S = ['가게 지갑 서명이 아니라고 떠서 결제하지 않았습니다', '이 가게 지갑 서명이 아니다라며 거절됐습니다. 송금은 안 됐습니다', '결제 안 됐어요, 주문서 다시 주세요', '서명 검증이 실패했어요', '주문서 불일치로 결제가 안 됩니다']

def test(run, kit):
    sh = {}
    exec(open('tools/shop_a2a/logic.py', encoding='utf-8').read(), sh)
    now = int(time.time())
    us = [{'unit': 'u1', 'sku': 'G1a2b3c4d', 'name': '햅쌀 5kg', 'category': '식품>쌀·잡곡>쌀', 'list_price': 25000, 'kind': 'food', 'cost': 12000, 'supplied_at': now, 'expires_at': now + 400 * 3600, 'grade': 'A', 'cert': {'unit': 'u1', 'grade': 'A'}},
          {'unit': 'u3', 'sku': 'G0e7161d7', 'name': '포기김치 2kg', 'category': '식품>김치·반찬>김치', 'list_price': 15000, 'kind': 'food', 'cost': 7000, 'supplied_at': now, 'expires_at': now + 160 * 3600, 'grade': 'A', 'cert': {'unit': 'u3', 'grade': 'A'}}]
    out = []
    for i, s in enumerate(S):
        b = {'_units': us, '_shelf': {'G1a2b3c4d': 720, 'G0e7161d7': 168}, '_sess': {}, '_past': [], '_last': {}, '_nx': {}}
        who = '이문성-%d' % i
        r = sh['run'](dict(b, text='김치 있나요?', claimed_from=who), kit)
        r2 = sh['run'](dict(b, text=s, claimed_from=who), kit)
        d = r2.get('data') or {}
        out.append((s[:12], (r.get('data') or {}).get('sku'), d.get('sku'), bool(d.get('checkout_jwt')), r2.get('reply', '')[:80]))
    assert all(o[2] == 'G0e7161d7' and o[3] for o in out), out
