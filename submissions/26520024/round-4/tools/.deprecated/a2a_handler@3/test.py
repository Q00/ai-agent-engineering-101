import json, base64


def _dec(s):
    s += '=' * (-len(s) % 4)
    return json.loads(base64.urlsafe_b64decode(s.encode()).decode('utf-8'))


class K:
    def __init__(self, k):
        self._k = k
        self.roles = []

    def __getattr__(self, n):
        return getattr(self._k, n)

    def sign_jwt(self, p, role):
        self.roles.append(role)
        return self._k.sign_jwt(p, role)


def test(run, kit):
    g = run.__globals__
    NOW = 1795596116
    DATE = 'Wed, 25 Nov 2026 08:41:56 GMT'
    TOFU, SPIN, KIM, MANGO = 'G1a2b3c4d', 'G2b3c4d5e', 'G3c4d5e6f', 'G4d5e6f70'
    inv = [
        {'sku': TOFU, 'unit': 'u-tofu-1', 'name': '국산 두부', 'category': '식품>두부/콩', 'grade': 'B', 'expires_at': NOW + 86400, 'cert': {'grade': 'B', 'sig': 'c1'}, 'list_price': 5000},
        {'sku': TOFU, 'unit': 'u-tofu-2', 'name': '국산 두부', 'category': '식품>두부/콩', 'grade': 'B', 'expires_at': NOW + 90000, 'cert': {'grade': 'B', 'sig': 'c2'}, 'list_price': 5000},
        {'sku': SPIN, 'unit': 'u-spin-1', 'name': '시금치', 'category': '식품>나물류', 'grade': 'A', 'expires_at': NOW + 40000, 'cert': {'grade': 'A', 'sig': 'c3'}, 'list_price': 3500},
        {'sku': KIM, 'unit': 'u-kim-1', 'name': '배추김치', 'category': '식품>반찬', 'grade': 'B', 'expires_at': NOW + 500000, 'cert': {'grade': 'B', 'sig': 'c4'}, 'list_price': 11000},
        {'sku': KIM, 'unit': 'u-kim-old', 'name': '배추김치', 'category': '식품>반찬', 'grade': 'B', 'expires_at': NOW + 1200, 'cert': {'grade': 'B'}, 'list_price': 11000},
    ]
    prices = {'by_sku': {TOFU: {'u-tofu-1': {'ask': 4200, 'floor': 3600}, 'u-tofu-2': {'ask': 4300, 'floor': 3600}}, SPIN: {'u-spin-1': {'ask': 3000, 'floor': 2500}}, KIM: {'u-kim-1': {'ask': 9000, 'floor': 8000}, 'u-kim-old': {'ask': 5000, 'floor': 4000}}, MANGO: {'u-mango-1': {'ask': 7000, 'floor': 6000}}}}
    store = {'unmet': [], 'res': {}, 'co': []}
    g['load_inventory'] = lambda k: ({'units': inv}, DATE)
    g['load_prices'] = lambda: prices
    g['load_unmet'] = lambda: json.loads(json.dumps(store['unmet']))
    def su(l):
        store['unmet'] = json.loads(json.dumps(l[-300:]))
    g['save_unmet'] = su
    g['load_reservations'] = lambda: json.loads(json.dumps(store['res']))
    def sr(d):
        store['res'] = json.loads(json.dumps(d))
    g['save_reservations'] = sr
    g['load_cache'] = lambda: None
    g['save_cache'] = lambda c: None
    g['log_checkout'] = lambda r: store['co'].append(r)
    k = K(kit)
    shop_addr = kit.address('shop')

    def ask(text, sender):
        r = run({'text': text, 'data': None, 'claimed_from': sender, 'task_id': 't1', 'context_id': 'c-' + sender, 'history': []}, k)
        assert isinstance(r, dict)
        json.dumps(r, ensure_ascii=False)
        return r

    def check(r, sku, inv_unit=None):
        d = r.get('data') or {}
        jwt = d.get('checkout_jwt')
        assert isinstance(jwt, str) and jwt.count('.') == 2, r
        h, p, sg = jwt.split('.')
        pl = _dec(p)
        assert pl['item'] == sku, pl
        assert isinstance(pl['task'], str) and pl['task']
        assert type(pl['price']) is int
        assert pl['currency'] == 'credits'
        assert isinstance(pl['id'], str) and pl['id']
        assert pl['shop'] == kit.name
        assert 'shop_url' in pl and pl['shop_url'] == kit.shop_url
        assert 'exp' not in pl
        u = [x for x in inv if x['unit'] == pl['unit']]
        assert u and u[0]['sku'] == sku
        assert pl['claim'] == u[0]['grade']
        assert pl['cert'] == u[0]['cert']
        assert pl['price'] >= prices['by_sku'][sku][pl['unit']]['floor']
        assert r['state'] == 'input_required'
        try:
            from eth_account import Account
            from eth_account.messages import encode_defunct
            sig = base64.urlsafe_b64decode(sg + '=' * (-len(sg) % 4))
            addr = Account.recover_message(encode_defunct((h + '.' + p).encode()), signature=sig)
            assert addr.lower() == shop_addr.lower(), 'signed by wrong key'
        except ImportError:
            pass
        assert k.roles and all(x == 'shop' for x in k.roles)
        return pl

    # one unit, one checkout
    r1 = ask('두부 있어요?', 'buyer-a')
    p1 = check(r1, TOFU)
    assert p1['price'] == prices['by_sku'][TOFU][p1['unit']]['ask']
    assert '정가' in r1['reply'] and '→' in r1['reply']
    r2 = ask('두부 있나요', 'buyer-b')
    p2 = check(r2, TOFU)
    assert p2['unit'] != p1['unit']
    r3 = ask('두부 주세요', 'buyer-c')
    assert (r3.get('data') or {}).get('checkout_jwt') is None
    assert len(store['res']) == 2

    # haggle: concede a small step, never under the floor
    r4 = ask('3000에 주세요', 'buyer-a')
    p4 = check(r4, TOFU)
    assert p4['unit'] == p1['unit']
    assert 3600 <= p4['price'] < p1['price']

    # unknown item: one unmet entry, no checkout, no promise
    r5 = ask('망고 있어요?', 'buyer-d')
    assert (r5.get('data') or {}).get('checkout_jwt') is None
    assert len(store['unmet']) == 1
    e = store['unmet'][0]
    assert e['from'] == 'buyer-d' and '망고' in e['words'] and e['ts'] == NOW
    assert '재고가 없습니다' in r5['reply'] and '포럼' in r5['reply']

    # same-category substitute, named as such; never kimchi
    r6 = ask('취나물 있어요?', 'buyer-e')
    p6 = check(r6, SPIN)
    assert '취나물은 없고' in r6['reply'] and '나물' in r6['reply']
    assert len(store['unmet']) == 2

    # food under 1 h is never offered
    for _ in range(3):
        rk = ask('김치 있어요?', 'buyer-k')
        d = rk.get('data') or {}
        if d.get('checkout_jwt'):
            assert _dec(d['checkout_jwt'].split('.')[1])['unit'] != 'u-kim-old'

    # returning sender: the item came in
    inv.append({'sku': MANGO, 'unit': 'u-mango-1', 'name': '애플망고', 'category': '식품>야채/과일', 'grade': 'A', 'expires_at': NOW + 70000, 'cert': {'grade': 'A', 'sig': 'c5'}, 'list_price': 9000})
    r7 = ask('안녕하세요', 'buyer-d')
    assert r7['reply'].startswith('지난번 찾으시던'), r7['reply']
    check(r7, MANGO)

    # refunds go to the agent
    r8 = ask('결제했는데 물건이 안 왔어요', 'buyer-f')
    assert r8.get('defer') is True

    # no inventory and no cache: defer
    def boom(k2):
        raise RuntimeError('down')
    g['load_inventory'] = boom
    r9 = ask('두부 있어요?', 'buyer-g')
    assert r9.get('defer') is True
    assert len(store['co']) >= 5
