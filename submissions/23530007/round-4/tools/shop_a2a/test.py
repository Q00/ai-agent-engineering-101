import time

def mk(unit, sku, name, cat):
    n = time.time()
    return {'unit': unit, 'sku': sku, 'name': name, 'category': cat, 'list_price': 10000, 'kind': 'food', 'cost': 4000, 'supplied_at': n, 'expires_at': n + 720 * 3600, 'grade': 'A', 'cert': {}}

def test(run, kit):
    inv = {'units': [mk('u1', 'G1', '감자 1kg', '식품>야채/과일>신선야채'), mk('u2', 'G2', '감귤 1kg', '식품>야채/과일>신선과일')]}
    r = run({'text': '과일 뭐 있어요?', 'claimed_from': 'c1', '_inv': inv}, kit)
    r2 = run({'text': '2번이요', 'claimed_from': 'c1', '_inv': inv}, kit)
    return [r.get('reply'), (r.get('data') or {}).get('sku'), r2.get('reply')]