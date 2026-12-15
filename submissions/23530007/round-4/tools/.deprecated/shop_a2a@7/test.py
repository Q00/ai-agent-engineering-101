import time
def test(run, kit):
    n = time.time()
    def U(i, sku, name, cat, lp, g, d):
        return {'unit': i, 'sku': sku, 'name': name, 'category': cat, 'list_price': lp, 'kind': 'food', 'cost': 1000,
                'supplied_at': n - 3600, 'expires_at': n + d * 86400, 'grade': g, 'cert': {'g': g}}
    inv = {'units': [U('u1', 'G1', '서울우유 1L', '유제품', 3000, 'A', 20), U('u2', 'G2', '쌈채소 모둠', '채소', 5000, 'A', 20),
                     U('u3', 'G3', '부사 사과 1kg', '과일', 9000, 'A', 20), U('u4', 'G4', '감귤 2kg', '과일', 8000, 'B', 20)]}
    w = {'claimed_from': 'tester'}
    r = run({'text': '우유 있어요?', '_inv': inv, **w}, kit)
    assert r['data']['sku'] == 'G1', r
    r = run({'text': '그걸로 주세요', '_inv': inv, **w}, kit)
    assert r['data']['sku'] == 'G1', r
    r = run({'text': '과일 있어요?', '_inv': inv, **w}, kit)
    assert 'G3' in (r['data']['sku'], 'G4')
    r2 = run({'text': '2번이요', '_inv': inv, **w}, kit)
    assert r2['data']['sku'] != r['data']['sku'], r2
    r = run({'text': '부추 있어요?', '_inv': inv, **w}, kit)
    assert r['data']['sku'] == 'G2', r