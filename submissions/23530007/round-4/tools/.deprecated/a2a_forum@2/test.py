import time


def test(run, kit):
    r = run({'op': 'check'}, kit)
    assert r['ok'], r
    assert r['names'][1] == '국내산 부추 1kg', r['names']
    assert all(len(n) <= 18 and '[' not in n for n in r['names']), r['names']
    from datetime import datetime, timezone
    now = time.time()
    d1, d0 = datetime.fromtimestamp(now + 20 * 86400, timezone.utc), datetime.fromtimestamp(now - 60, timezone.utc)
    outs = []
    for ex, sp in [(d1.isoformat().replace('+00:00', 'Z'), d0.isoformat().replace('+00:00', 'Z')), (d1.isoformat(), d0.isoformat()), (int(now + 20 * 86400), int(now - 60))]:
        u = {'unit': 'ut1', 'sku': 'SRICE', 'name': '2026년 햅쌀 5kg', 'category': '쌀·잡곡', 'list_price': 20000, 'kind': 'food', 'cost': 9000, 'supplied_at': sp, 'expires_at': ex, 'grade': 'A', 'cert': {'grade': 'A'}}
        ns = {}
        exec(open('tools/shop_a2a/logic.py', encoding='utf-8').read(), ns)
        out = ns['run']({'text': '쌀 있나요?', 'data': {}, 'claimed_from': 'tester', 'task_id': 't1', 'context_id': 'c1', 'history': [], '_units': [u], '_shelf': {'SRICE': 720}}, kit)
        outs.append(out)
        if 'checkout_jwt' in (out.get('data') or {}):
            return
    assert False, outs
