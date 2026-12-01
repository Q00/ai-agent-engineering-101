import uuid

class FakeKit:
    name = 'choo-chu'
    shop_url = 'https://example.test/'
    market = 'https://market.ourolabs.ai'
    testing = True
    def __init__(self):
        self.payloads = []
    def token(self, role):
        return 'test'
    def sign_jwt(self, payload, role):
        self.payloads.append(payload)
        return 'h.p.s'

def test(run, kit):
    fk = FakeKit()
    uid = 'U' + uuid.uuid4().hex[:8]
    inv = {'units': [{'unit': uid, 'sku': 'SKU' + uid, 'name': '테스트 새우과자 100g', 'category': '식품>과자>스낵', 'list_price': 10000, 'kind': 'food', 'cost': 5000, 'grade': 'A', 'cert': {'cert': {'unit': uid}, 'sig': 'x'}}]}
    ctx = 'ctx-' + uid
    base = {'_inventory': inv, 'context_id': ctx}
    r = run(dict(base, text='새우과자 있나요?'), fk)
    assert not r.get('data'), 'checkout on first inquiry'
    assert not fk.payloads, 'signed on first inquiry'
    assert '10000' in r['reply'] and 'A' in r['reply'], r
    r = run(dict(base, text='좀 깎아 주세요'), fk)
    assert not r.get('data'), 'checkout on haggle'
    assert '9000' in r['reply'], r
    r = run(dict(base, text='네 살게요'), fk)
    assert r.get('data', {}).get('checkout_jwt') == 'h.p.s', r
    p = fk.payloads[-1]
    assert set(p.keys()) == {'id', 'shop', 'shop_url', 'item', 'price', 'task', 'currency', 'iat', 'unit', 'cert', 'claim'}, sorted(p.keys())
    assert isinstance(p['price'], int) and p['price'] == 9000, p
    assert p['price'] >= 5768, 'below floor'
    assert p['unit'] == uid and p['item'] == 'SKU' + uid and p['claim'] == 'A', p
    assert p['currency'] == 'credits' and isinstance(p['iat'], int) and p['shop'] == 'choo-chu', p
    r3 = run({'_inventory': inv, 'context_id': 'other-' + uid, 'text': '우주선 있나요?'}, fk)
    assert not r3.get('data'), 'checkout for unknown item'
    assert '새우과자' not in r3.get('reply', ''), 'unrelated suggestion'
    return True
