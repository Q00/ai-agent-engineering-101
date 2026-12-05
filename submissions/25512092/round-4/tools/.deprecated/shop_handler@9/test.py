import os


class FK:
    market = 'https://market.ourolabs.ai'
    name = 'choo-chu'
    shop_url = 'https://example.invalid/'

    def token(self, role):
        return 'x'

    def address(self, role):
        return '0x0'

    def sign_jwt(self, payload, role):
        return 'jwt.' + payload['unit']


def test(run, kit):
    sp = 'test_state.json'
    lp = 'test_ledger.jsonl'
    for p in (sp, lp):
        try:
            os.remove(p)
        except Exception:
            pass
    inv = [
        {'unit': 'u1', 'sku': 'G1', 'name': '신라면 5개입', 'category': '식품 > 라면', 'list_price': 5000, 'cost': 3000, 'grade': 'A'},
        {'unit': 'u2', 'sku': 'G2', 'name': '우리쌀 떡국떡', 'category': '식품 > 떡', 'list_price': 9000, 'cost': 6000, 'grade': 'A'},
        {'unit': 'u3', 'sku': 'G3', 'name': '백미 쌀 5kg', 'category': '식품 > 쌀', 'list_price': 20000, 'cost': 15000, 'grade': 'C'},
    ]

    def call(ctx, text):
        return run({'text': text, 'context_id': ctx, '_inventory': inv, '_state': sp, '_ledger': lp}, FK())

    r = call('c1', '쌀 5kg 주세요')
    assert 'checkout_jwt' not in (r.get('data') or {}), r
    r = call('c1', '네 살게요')
    assert 'checkout_jwt' in (r.get('data') or {}), r
    r = call('c2', '신라면 얼마예요')
    assert 'checkout_jwt' not in (r.get('data') or {}), r
    r = call('c2', '결제는 보류할게요')
    assert 'checkout_jwt' not in (r.get('data') or {}), r
    r = call('c3', '쌀 살게요')
    assert 'checkout_jwt' not in (r.get('data') or {}), r
    call('c4', '신라면 얼마예요')
    r = call('c4', '좀 깎아주세요')
    assert '4,500' in r['reply'], r
    assert call('c5', '40개 주세요').get('defer') is True
    return {'ok': True}
