import os

class FK:
    market = 'https://market.ourolabs.ai'
    shop_url = 'https://example.test/'
    name = 'choo-chu'
    captured = None
    def token(self, role):
        return 'tok'
    def address(self, role):
        return '0x943805646864aa174e90c330b795019b16E1D262'
    def sign_jwt(self, payload, role):
        self.captured = dict(payload)
        return 'jwt.test.sig'

def _clean():
    for p in ['test_state.json', 'test_ledger.jsonl']:
        if os.path.exists(p):
            os.remove(p)

def test(run, kit):
    _clean()
    sp = 'test_state.json'
    lp = 'test_ledger.jsonl'
    inv = [{'unit': 'u1', 'sku': 'SKU1', 'name': '신라면 멀티팩', 'category': '식품>라면', 'list_price': 2000, 'grade': 'A', 'cert': 'CERT1'}]
    fk = FK()
    base = {'_inventory': inv, '_state': sp, '_ledger': lp, 'claimed_from': 'cust1', 'context_id': 't1'}
    r1 = run(dict(base, text='라면 있어요?'), fk)
    assert 'reply' in r1
    assert fk.captured is None
    r2 = run(dict(base, text='네 살게요'), fk)
    assert (r2.get('data') or {}).get('checkout_jwt') == 'jwt.test.sig'
    c = fk.captured
    assert c['shop'] == 'choo-chu' and c['unit'] == 'u1' and c['item'] == 'SKU1'
    assert c['price'] == 2000 and c['claim'] == 'A' and c['cert'] == 'CERT1' and c['currency'] == 'credits'
    r3 = run({'_inventory': inv, '_state': sp, '_ledger': lp, 'claimed_from': 'cust2', 'context_id': 't2', 'text': '라면 주세요'}, fk)
    assert 'checkout_jwt' not in (r3.get('data') or {})
    r4 = run({'_inventory': inv, '_state': sp, '_ledger': lp, 'claimed_from': 'cust2', 'context_id': 't2', 'text': '네 살게요'}, fk)
    assert 'checkout_jwt' not in (r4.get('data') or {})
    _clean()
    return True
