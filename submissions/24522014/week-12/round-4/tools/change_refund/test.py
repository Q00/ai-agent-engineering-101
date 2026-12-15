def test(run, kit):
    CW = 10 ** 15
    NOW = 1796200000
    ME = '0x00000000000000000000000000000000000000aa'
    PAYER = '0x00000000000000000000000000000000000000bb'
    class R:
        def __init__(s, j): s._j, s.status_code = j, 200
        def json(s): return s._j
    class H:
        def __init__(s, to=ME, frm=PAYER, age=3600):
            s.to, s.frm, s.age, s.calls = to, frm, age, []
        def get(s, url, **kw):
            s.calls.append(url)
            if url.endswith('/api/shops'): return R({'shops': [{'name': 'other', 'pubkey': '0xcc'}, {'name': kit.name, 'pubkey': ME.upper().replace('0X', '0x')}]})
            if url.endswith('/api/chain'): return R({'credit_wei': CW})
            raise AssertionError(url)
        def post(s, url, json=None, **kw):
            s.calls.append(json['method'])
            if json['method'] == 'eth_getTransactionByHash':
                return R({'result': {'hash': json['params'][0], 'from': s.frm, 'to': s.to, 'blockNumber': '0x10'}})
            if json['method'] == 'eth_getBlockByNumber':
                a = s.age(json['params'][0]) if callable(s.age) else s.age
                return R({'result': {'number': json['params'][0], 'timestamp': hex(int(NOW - a))}})
            raise AssertionError(json)
    paid = []
    def pay(to, wei, data, role='shop'):
        assert role == 'shop'
        paid.append((to.lower(), wei // CW)); return '0xback%d' % len(paid)
    def sale(o, buyer='김손님-1a2b', sku='Grice', name='독도사랑 새청무 쌀 5kg', amount=11000, tx='0xsale'):
        return {'order': o, 'buyer': buyer, 'sku': sku, 'item': sku, 'name': name, 'amount': amount, 'tx_hash': tx}
    def go(sales, rec=None, h=None, wrec=None, **a):
        x = dict({'test_http': h or H(), 'test_pay': pay, 'test_sales': sales, 'test_rec': rec or {}, 'test_wrec': wrec or {}, 'test_now': NOW}, **a)
        return run(x, kit), x.get('test_saved')
    S = {'10': sale('o-r1'), '11': sale('o-k1', sku='Gkim', name='총각김치 2kg', amount=7400),
         '12': sale('o-x1', buyer='이손님-3c4d', amount=9000), '13': sale('o-m1', buyer='박손님-5e6f', sku='G0667d440', name='지누스 매트리스', amount=295000)}
    # no buyer, unknown buyer: nothing paid, no network
    h = H(); r, _ = go(S, h=h)
    assert r['status'] == 'need_buyer' and not paid and not h.calls, r
    r, _ = go(S, buyer='모르는-0000', h=h)
    assert r['status'] == 'no_recorded_sale' and not paid and not h.calls, r
    # item that the buyer never bought
    r, _ = go(S, buyer='김손님-1a2b', item='매트리스', h=h)
    assert r['status'] == 'no_matching_order' and not paid and not h.calls and '총각김치 2kg' in r['their_orders'], r
    # within 24 h: the named item is refunded in full to the wallet that paid, once
    r, s1 = go(S, buyer='김손님-1a2b', item='쌀')
    assert r['status'] == 'sent' and r['order'] == 'o-r1' and paid == [(PAYER, 11000)] and r['tx'] == '0xback1', (r, paid)
    assert s1['done']['o-r1']['status'] == 'sent' and s1['done']['o-r1']['buyer'] == '김손님-1a2b', s1
    r, _ = go(S, rec=s1, buyer='김손님-1a2b', item='쌀')
    assert r['status'] == 'already_refunded' and r['tx'] == '0xback1' and len(paid) == 1, r
    # one change-of-mind refund per buyer per 24 h
    r, _ = go(S, rec=s1, buyer='김손님-1a2b', item='김치')
    assert r['status'] == 'buyer_limit' and len(paid) == 1, r
    paid.clear()
    # no item named: the most recent eligible order
    r, _ = go(S, buyer='김손님-1a2b')
    assert r['status'] == 'sent' and r['order'] == 'o-k1' and paid == [(PAYER, 7400)], r
    paid.clear()
    # more than 24 h after the sale: not refunded
    r, _ = go(S, buyer='이손님-3c4d', h=H(age=25 * 3600))
    assert r['status'] == 'outside_24h' and not paid and 'over_24h' in str(r['orders']), r
    # the payment did not go to our wallet: not refunded
    r, _ = go(S, buyer='이손님-3c4d', h=H(to='0x00000000000000000000000000000000000000dd'))
    assert r['status'] == 'outside_24h' and not paid and 'payer_unverified' in str(r['orders']), r
    # an order the warranty already refunded is not refunded again
    r, _ = go(S, buyer='박손님-5e6f', wrec={'done': {'o-m1': {'status': 'sent', 'tx': '0xw1', 'amount': 295000}}})
    assert r['status'] == 'already_refunded' and r['tx'] == '0xw1' and not paid, r
    # the mattress within 24 h: refunded (below MAX_REFUND)
    r, s2 = go(S, buyer='박손님-5e6f', item='매트리스')
    assert r['status'] == 'sent' and paid == [(PAYER, 295000)], r
    paid.clear()
    # day cap: 295,000 + 300,000 already today, a further 9,000 would pass 600,000; one older than 24 h does not count
    big = {'o-a': {'status': 'sent', 'amount': 295000, 'buyer': 'a', 'at': NOW - 100}, 'o-b': {'status': 'sent', 'amount': 300000, 'buyer': 'b', 'at': NOW - 200},
           'o-c': {'status': 'sent', 'amount': 300000, 'buyer': 'c', 'at': NOW - 90000}}
    r, _ = go(S, rec={'done': big}, buyer='이손님-3c4d')
    assert r['status'] == 'day_cap' and not paid, r
    # a refund that failed after it started stops the tool for good
    def bad(to, wei, data, role='shop'): raise RuntimeError('no receipt')
    r, s3 = go(S, buyer='이손님-3c4d', test_pay=bad)
    assert r['status'] == 'stopped' and s3['done']['o-x1']['status'] == 'sending' and s3['stopped']['order'] == 'o-x1', r
    r, _ = go(S, rec=s3, buyer='김손님-1a2b')
    assert r['status'] == 'stopped' and not paid, r
    return 'ok'
