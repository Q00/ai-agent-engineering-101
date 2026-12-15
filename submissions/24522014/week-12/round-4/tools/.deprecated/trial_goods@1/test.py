import time

def test(run, kit):
    MA = '0x00000000000000000000000000000000000000aa'
    CW = 10 ** 15
    class R:
        def __init__(s, code, j): s.status_code, s._j = code, j
        def json(s): return s._j
    def quote(grade='B', cost=210000, total=212000, to=MA, kind='goods', wei=None):
        return R(402, {'quote': 'q-' + grade + str(cost), 'units': [{'unit': 'u-m', 'sku': 'G0667d440', 'kind': kind, 'grade': grade, 'cost': cost}],
                       'total': total, 'pay': {'to': to, 'wei': str(wei if wei is not None else total * CW), 'data': '0x'}})
    class H:
        def __init__(s, quotes, inv=(), open_=True, final=200):
            s.quotes, s.inv, s.open, s.final, s.posts = list(quotes), list(inv), open_, final, []
        def get(s, url, **kw):
            if url.endswith('/api/inventory'): return R(200, {'units': s.inv})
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
    def go(h, rec=None):
        a = {'test_http': h, 'test_pay': pay, 'test_rec': rec or {}}
        return run(a, kit), a.get('test_saved')
    r, _ = go(H([], open_=False))
    assert r['status'] == 'closed' and not paid, r
    h = H([quote('C', 150000, 150000), quote('B', 210000, 212000)])
    r, saved = go(h)
    assert r['status'] == 'bought' and r['bought']['grade'] == 'B' and r['bought']['cost'] == 210000 and r['skipped'] == ['grade_C'], r
    assert paid == [(MA, 212000 * CW, 'shop')] and saved['bought']['tx'] == '0xtx', (paid, saved)
    assert [p for p in h.posts if 'tx_hash' in p] == [{'quote': 'q-B210000', 'tx_hash': '0xtx'}], h.posts
    paid.clear()
    r, _ = go(H([quote('B', 245000, 246000), quote('A', 230000, 251000), quote('B', 200000, 200000, to='0xbad'), quote('B', 200000, 200000, kind='food'), quote('B', 200000, 200000, wei=1)]))
    assert r['status'] == 'not_bought' and not paid, r
    r, _ = go(H([quote()]), rec={'bought': {'cost': 1}})
    assert r['status'] == 'already' and not paid, r
    r, saved = go(H([quote()], inv=[{'sku': 'G0667d440', 'unit': 'u-x', 'cost': 205000, 'grade': 'B'}]))
    assert r['status'] == 'already' and saved['bought']['unit'] == 'u-x' and not paid, r
    r, saved = go(H([quote(), quote()], final=500))
    assert r['status'] == 'stopped' and len(paid) == 1 and saved['stopped']['tx'] == '0xtx', (r, paid)
    paid.clear()
    r, _ = go(H([quote()]), rec=saved)
    assert r['status'] == 'stopped' and not paid, r
    return 'ok'
