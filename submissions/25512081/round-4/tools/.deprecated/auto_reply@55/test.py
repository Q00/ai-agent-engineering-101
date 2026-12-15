import math

def test(run, kit):
    units = [{'unit': 'U1', 'sku': 'G08f8a849', 'name': '새청무쌀 5kg', 'grade': 'A', 'cost': 5000, 'list_price': 13000, 'expires_at': 0}]
    pr = {'A': 0.9, 'override': {}, 'median': {'G08f8a849': 12300}}
    base = run({'text': '쌀 5kg 주세요', '_prices': pr, '_units': units, '_buyers': {}, '_referrals': {}}, kit)
    assert base.get('state') == 'completed'
    ch = base['data']['checkouts'][0]
    assert ch['price'] >= math.ceil((5000 + 210) / 0.99)
    assert '결제서' in base['reply']
    rr = run({'text': '소개 홍길동 쌀 5kg', '_prices': pr, '_units': units, '_buyers': {'홍길동': 2}, '_referrals': {}}, kit)
    p2 = rr['data']['checkouts'][0]['price']
    assert p2 < ch['price']
    assert p2 >= math.ceil((5000 + 210) / 0.99)
