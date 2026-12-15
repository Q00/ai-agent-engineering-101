import time

def test(run, kit):
    MA = '0x00000000000000000000000000000000000000aa'
    CW = 10 ** 15
    NOW = 1796200000
    FOOD = {'sku': 'Grice', 'unit': 'u-r', 'kind': 'food'}
    class R:
        def __init__(s, code, j): s.status_code, s._j = code, j
        def json(s): return s._j
    def quote(grade='B', cost=210000, total=212000, to=MA, kind='goods', wei=None):
        return R(402, {'quote': 'q-' + grade + str(cost), 'units': [{'unit': 'u-m', 'sku': 'G0667d440', 'kind': kind, 'grade': grade, 'cost': cost}],
                       'total': total, 'pay': {'to': to, 'wei': str(wei if wei is not None else total * CW), 'data': '0x'}})
    class H:
        def __init__(s, quotes, inv=(FOOD,), open_=True, final=200, inv_code=200):
            s.quotes, s.inv, s.open, s.final, s.inv_code, s.posts = list(quotes), list(inv), open_, final, inv_code, []
        def get(s, url, **kw):
            if url.endswith('/api/inventory'): return R(s.inv_code, {'units': s.inv} if s.inv_code == 200 else {'error': 'x'})
            if url.endswith('/api/restock'): return R(200, {'open': s.open, 'closes_at': time.time() + 150, 'opens_at': 123})
            if url.endswith('/api/chain'): return R(200, {'market_address': MA.upper().replace('0X', '0x'), 'credit_wei': CW})
            raise AssertionError(url)
        def post(s, url, json=None, **kw):
            s.posts.append(json)
            if 'tx_hash' in (json or {}): return R(s.final, {'ok': True})
            return s.quotes.pop(0) if s.quotes else R(500, {})
    paid = []
    def pay(to, wei, data, role='shop'):
        paid.append((to, wei, role)); return '0xtx'
    def go(h, rec=None, now=NOW):
        a = {'test_http': h, 'test_pay': pay, 'test_rec': rec or {}, 'test_now': now}
        return run(a, kit), a.get('test_saved')
    r, _ = go(H([], open_=False))
    assert r['status'] == 'closed' and not paid, r
    # first buy: C quote skipped, B bought
    h = H([quote('C', 150000, 150000), quote('B', 210000, 212000)])
    r, saved = go(h)
    assert r['status'] == 'bought' and r['bought']['grade'] == 'B' and r['skipped'] == ['grade_C'] and r['times'] == 1, r
    assert paid == [(MA, 212000 * CW, 'shop')] and saved['bought']['at'] == NOW, (paid, saved)
    paid.clear()
    # still in stock: no buy
    mat = {'sku': 'G0667d440', 'unit': 'u-m', 'kind': 'goods'}
    r, _ = go(H([quote()], inv=[FOOD, mat]), rec=saved, now=NOW + 3600)
    assert r['status'] == 'in_stock' and not paid, r
    # sold (gone from stock) the next day: buy one again, the sold one goes to history
    r, s2 = go(H([quote('A', 220000, 221000)]), rec=saved, now=NOW + 90000)
    assert r['status'] == 'bought' and r['times'] == 2 and len(paid) == 1 and s2['history'][0]['sold_seen'] == NOW + 90000 and s2['bought']['grade'] == 'A', (r, s2)
    paid.clear()
    # a third within 24 h of two buys: day cap
    r2, _ = go(H([quote()]), rec={'history': [{'unit': 'a', 'at': NOW - 100}, {'unit': 'b', 'at': NOW - 50}]}, now=NOW)
    assert r2['status'] == 'day_cap' and not paid, r2
    paid.clear()
    # inventory unreadable or empty: never buy
    for hh in (H([quote()], inv_code=500), H([quote()], inv=[])):
        r, _ = go(hh, rec=saved, now=NOW + 90000)
        assert r['status'] == 'inventory_unreadable' and not paid, r
    # caps and checks
    r, _ = go(H([quote('B', 245000, 246000), quote('A', 230000, 251000), quote('B', 200000, 200000, to='0xbad'), quote('B', 200000, 200000, kind='food')]))
    assert r['status'] == 'not_bought' and not paid, r
    # paid but supply failed: stopped, never again
    r, s3 = go(H([quote(), quote()], final=500))
    assert r['status'] == 'stopped' and len(paid) == 1 and s3['stopped']['tx'] == '0xtx', (r, paid)
    paid.clear()
    r, _ = go(H([quote()]), rec=s3)
    assert r['status'] == 'stopped' and not paid, r
    return 'ok'
