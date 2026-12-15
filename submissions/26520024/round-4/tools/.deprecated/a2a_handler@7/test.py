import json, re, email.utils

NOW = 1795646475


def test(run, kit):
    g = run.__globals__
    st = {'res': {}, 'co': [], 'off': [], 'un': {}, 'fail': False}
    me = kit.address('shop')
    H = {'date': email.utils.formatdate(NOW, usegmt=True)}

    def unit(sku, uid, name, cat, grade, hours, cost, lp):
        u = {'sku': sku, 'unit': uid, 'name': name, 'category': cat, 'cost': cost, 'list_price': lp}
        if hours is not None:
            u['expires_at'] = NOW + int(hours * 3600)
        if grade:
            u['grade'] = grade
            u['cert'] = {'unit': uid, 'grade': grade, 'sig': 'x'}
        return u

    INV = [unit('G1a2b3c4d', 'u-c1', '취나물 300g', '채소', 'A', 10, 1000, 2000),
           unit('G1a2b3c4d', 'u-c2', '취나물 300g', '채소', 'B', 20, 1000, 2000),
           unit('G1a2b3c4d', 'u-cx', '취나물 300g', '채소', 'A', 0.5, 1000, 2000),
           unit('G7debc60c', 'u-k1', '콩나물 500g', '채소', 'A', 30, 1000, 2000),
           unit('G5a170ced', 'u-s1', '숙주 1kg', '채소', 'A', 5, 1000, 2000),
           unit('G81ed2825', 'u-w1', '생수 2L', '음료', 'A', None, 1000, 2000),
           unit('G81ed2825', 'u-w2', '생수 2L', '음료', 'A', None, 1000, 2000),
           unit('Gdeadbeef', 'u-t1', '두부 한모', '두부류', 'A', 40, 1000, 2000),
           unit('G0000aaaa', 'u-n1', '김 10매', '건어물', None, 100, 1000, 2000)]
    E = {'ask': 1500, 'floor': 1400}
    PR = {'by_sku': {'G1a2b3c4d': {'u-c1': E, 'u-c2': E, 'u-cx': E}, 'G7debc60c': E, 'G5a170ced': E,
                     'G81ed2825': {'u-w1': {'ask': 1500, 'floor': 1400, 'warranty_hours': 500}, 'u-w2': E}, 'G0000aaaa': E}}

    class R:
        def __init__(s, code, body):
            s.status_code = code
            s._b = body
            s.headers = H

        def json(s):
            return s._b

    class FakeHttpx:
        @staticmethod
        def get(url, headers=None, timeout=None, **kw):
            if url.endswith('/api/inventory'):
                if st['fail']:
                    raise Exception('timeout')
                return R(200, {'units': INV})
            if url.endswith('/api/shops'):
                return R(200, {'shops': [{'name': '남의가게', 'url': 'https://other.example', 'wallet': '0x1'}, {'name': kit.name, 'url': 'https://listed.example/shop', 'wallet': me}]})
            return R(404, {})

    g['httpx'] = FakeHttpx
    g['_C'].clear()
    g['load_prices'] = lambda: PR
    g['load_reservations'] = lambda: json.loads(json.dumps(st['res']))
    g['load_checkouts'] = lambda: list(st['co'])
    g['load_offers'] = lambda: list(st['off'])
    g['load_unmet'] = lambda: dict(st['un'])

    def setter(k):
        def f(v):
            st[k] = v
            return True
        return f
    g['save_reservations'] = setter('res')
    g['save_checkouts'] = setter('co')
    g['save_offers'] = setter('off')
    g['save_unmet'] = setter('un')

    def ask(t, c):
        return run({'text': t, 'data': None, 'claimed_from': None, 'task_id': c, 'context_id': c, 'history': []}, kit)

    def chk(r):
        assert r.get('state') == 'input_required', r
        jwt = r['data']['checkout_jwt']
        p, addr = g['decode_jwt'](jwt)
        assert addr.lower() == me.lower(), (addr, me)
        assert re.fullmatch('G[0-9a-f]{8}', p['item']), p
        assert isinstance(p['task'], str) and p['task']
        assert type(p['price']) is int
        assert p['currency'] == 'credits'
        assert p['shop_url'] == 'https://listed.example/shop', p['shop_url']
        assert 'cert' not in p or isinstance(p['cert'], dict)
        assert isinstance(p['id'], str) and p['id'].startswith('co-')
        u = [x for x in INV if x['unit'] == p['unit']][0]
        assert p['item'] == u['sku']
        assert 'claim' in p and p['claim'] == u['grade'], p
        assert 'warranty_hours' in p and type(p['warranty_hours']) is int and 0 <= p['warranty_hours'] <= 72
        assert p['iat'] == NOW
        assert p['price'] >= 1400
        assert len(r['reply']) < 1800 and '정가' in r['reply']
        return p

    p1 = chk(ask('취나물 있어요?', 'c1'))
    assert p1['item'] == 'G1a2b3c4d' and p1['unit'] == 'u-c1' and p1['price'] == 1500
    p2 = chk(ask('콩나물 주세요', 'c2'))
    assert p2['item'] == 'G7debc60c'
    p3 = chk(ask('생수 있나요?', 'c3'))
    p4 = chk(ask('생수 하나 더 주세요', 'c4'))
    assert p3['item'] in ('G81ed2825', 'G09b4f5ce') and p4['item'] in ('G81ed2825', 'G09b4f5ce')
    assert p3['unit'] != p4['unit']
    p5 = chk(ask('시금치 있어요?', 'c5'))
    assert p5['unit'] not in (p1['unit'], p2['unit'], 'u-cx')
    assert [x for x in INV if x['unit'] == p5['unit']][0]['category'] == '채소'
    p6 = chk(ask('너무 비싸요 깎아주세요', 'c1'))
    assert p6['unit'] == 'u-c1' and 1400 <= p6['price'] < 1500
    p7 = chk(ask('100 크레딧에 주세요', 'c1'))
    assert p7['price'] == 1400
    p8 = chk(ask('1450', 'c2'))
    assert p8['price'] == 1450 and p8['unit'] == p2['unit']
    assert len(st['co']) == 8 and all('checkout_jwt' in e for e in st['co'])
    assert len(set(e['payload']['task'] for e in st['co'])) == 8
    assert 'u-c1' in st['res']['units'] and 'u-cx' not in st['res']['units']
    r = ask('두부 있어요?', 'c6')
    assert r.get('defer') is True, r
    r = ask('결제했는데 정산이 안 됐어요', 'c7')
    assert 'checkout_jwt' not in (r.get('data') or {}) and '주문번호' in r['reply']
    r = ask('환불 부탁해요 co-abc12345 0x' + 'a' * 64, 'c7')
    assert r.get('defer') is True
    st['fail'] = True
    g['_C'].pop('inv', None)
    r = ask('라면 있어요?', 'c8')
    assert r['state'] == 'input_required' and 'checkout_jwt' not in r['data'] and isinstance(r['reply'], str)
