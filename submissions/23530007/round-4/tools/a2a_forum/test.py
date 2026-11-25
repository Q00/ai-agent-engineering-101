import time
from datetime import datetime, timezone, timedelta


def test(run, kit):
    r = run({'op': 'check'}, kit)
    assert r.get('ok'), r
    now = datetime.now(timezone.utc)
    u = {'unit': 'u1', 'sku': 'G0467ce40', 'name': '2026년 햅쌀 5kg', 'category': '식품>쌀·잡곡>쌀',
         'list_price': 20000, 'kind': 'food', 'cost': 9000, 'grade': 'A', 'cert': {'unit': 'u1', 'grade': 'A'},
         'supplied_at': now.isoformat(), 'expires_at': (now + timedelta(days=25)).isoformat()}
    ns = {}
    exec(open('tools/shop_a2a/logic.py', encoding='utf-8').read(), ns)
    out = ns['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': 'tester1', '_units': [u],
                     '_shelf': {'G0467ce40': 720}, '_sess': {}}, kit)
    assert (out.get('data') or {}).get('checkout_jwt'), out
