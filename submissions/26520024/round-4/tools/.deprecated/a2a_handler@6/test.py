import json, email.utils

NOW = 1795637400


def test(run, kit):
    g = run.__globals__
    H = 3600
    units = [
        {'sku': 'G159be1f8', 'name': '[반찬천국] 취나물', 'category': '반찬', 'unit': 'u-a1', 'grade': 'C', 'cost': 1000, 'list_price': 2500, 'expires_at': NOW + 50 * H, 'cert': 'c-a1'},
        {'sku': 'G159be1f8', 'name': '[반찬천국] 취나물', 'category': '반찬', 'unit': 'u-a2', 'grade': 'B', 'cost': 1000, 'list_price': 2500, 'expires_at': NOW + 60 * H, 'cert': 'c-a2'},
        {'sku': 'G7debc60c', 'name': '국산 콩나물 300g', 'category': '채소', 'unit': 'u-k1', 'grade': 'B', 'cost': 900, 'list_price': 2000, 'expires_at': NOW + 30 * H, 'cert': 'c-k1'},
        {'sku': 'G5a170ced', 'name': '아삭 숙주나물', 'category': '채소', 'unit': 'u-s1', 'grade': 'C', 'cost': 900, 'list_price': 2000, 'expires_at': NOW + 5 * H, 'cert': 'c-s1'},
        {'sku': 'G15c40a40', 'name': '포기김치 1kg', 'category': '반찬', 'unit': 'u-g2', 'grade': 'A', 'cost': 3000, 'list_price': 9000, 'expires_at': NOW + 2 * H, 'cert': 'c-g2'},
        {'sku': 'G02f9f99c', 'name': '한상궁김치 총각김치 2kg', 'category': '반찬', 'unit': 'u-g1', 'grade': 'A', 'cost': 5000, 'list_price': 12000, 'expires_at': NOW + 100 * H, 'cert': 'c-g1'},
        {'sku': 'Gramen01', 'name': '라면 5개', 'category': '가공', 'unit': 'u-r1', 'grade': None, 'cost': 500, 'list_price': 3000, 'cert': 'c-r1'},
    ]
    by = {}
    for u in units:
        by.setdefault(u['sku'], {})[u['unit']] = {'ask': 2000, 'floor': 1500}
    prices = {'by_sku': by}
    store = {'res': {}, 'co': [], 'un': {}}
    g['load_prices'] = lambda: prices
    g['load_reservations'] = lambda: json.loads(json.dumps(store['res']))
    g['save_reservations'] = lambda r: store.__setitem__('res', r) or True
    g['load_checkouts'] = lambda: list(store['co'])
    g['save_checkouts'] = lambda c: store.__setitem__('co', c) or True
    g['load_unmet'] = lambda: dict(store['un'])
    g['save_unmet'] = lambda u: store.__setitem__('un', u) or True

    class R:
        status_code = 200
        headers = {'date': email.utils.formatdate(NOW, usegmt=True)}

        def json(self):
            return {'units': units, 'now': NOW}

    class FakeHttpx:
        @staticmethod
        def get(*a, **k):
            return R()
    g['httpx'] = FakeHttpx

    def ask(text, task):
        return run({'text': text, 'data': None, 'claimed_from': 'x', 'task_id': task, 'context_id': task, 'history': []}, kit)

    a = ask('취나물 있어요?', 't1')
    b = ask('취나물 있어요?', 't2')
    assert a.get('state') == 'input_required', a
    ua, ub = a['data']['unit'], b['data']['unit']
    assert ua != ub and {ua, ub} == {'u-a1', 'u-a2'}, (ua, ub)
    c = ask('취나물 있어요?', 't3')
    assert 'checkout_jwt' not in (c.get('data') or {}) or c['data']['unit'] not in (ua, ub), c

    k = ask('콩나물 1kg 있나요', 't4')
    assert k['data']['sku'] == 'G7debc60c', k
    m = ask('김치 있어요?', 't5')
    assert m['data']['sku'] == 'G02f9f99c', m

    payload, signer = g['decode_jwt'](a['data']['checkout_jwt'])
    for f in ('id', 'shop', 'shop_url', 'item', 'price', 'task', 'currency', 'iat', 'unit', 'cert', 'claim', 'warranty_hours'):
        assert f in payload, f
    assert signer.lower() == kit.address('shop').lower(), (signer, kit.address('shop'))
    assert payload['item'] == 'G159be1f8'
    assert isinstance(payload['task'], str)
    assert type(payload['price']) is int and payload['price'] == 2000
    assert payload['unit'] == ua
    assert payload['currency'] == 'credits'
    assert payload['iat'] == NOW
    assert payload['warranty_hours'] == 0
    assert payload['claim'] in ('A', 'B', 'C')
    assert payload['shop'] == kit.name

    h = ask('100원에 주세요', 't1')
    assert h['data']['unit'] == ua, h
    assert 1500 <= h['data']['price'] < 2000, h
    for _ in range(30):
        h = ask('100원', 't1')
    assert h['data']['price'] == 1500, h
    p2, _ = g['decode_jwt'](h['data']['checkout_jwt'])
    assert type(p2['price']) is int and p2['price'] >= 1500

    o = ask('2500원에 살게요', 't2')
    assert o['data']['price'] == 2500 and o['data']['unit'] == ub, o

    r = ask('결제했는데 정산이 안 됐어요', 't9')
    assert 'checkout_jwt' not in (r.get('data') or {}) and '주문번호' in r['reply'], r
    d = ask('주문번호 co-abcdef123 tx 0x' + 'ab' * 32, 't9')
    assert d.get('defer') is True, d

    n = ask('라면 있어요?', 't10')
    assert (n.get('data') or {}).get('unit') != 'u-r1', n
    assert 'None' not in n.get('reply', ''), n
    assert len(store['co']) >= 5
    assert all(isinstance(v, dict) and 'expires' in v for v in store['res'].values())
