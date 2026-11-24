def test(run, kit):
    now = 1795519700
    def U(n, sku, nm, cat='food'):
        return {'unit': n, 'sku': sku, 'name': nm, 'category': cat, 'kind': 'food', 'list_price': 10000, 'cost': 5000, 'supplied_at': now - 3600, 'expires_at': now + 86400 * 3, 'grade': 'A', 'cert': {}}
    inv = [U('u1', 'G1', 'Fresh 노르웨이산 자반고등어', '생선'), U('u2', 'G2', '소화가잘되는우유', '유제품')]
    r = run({'text': '고등어 있어요? 예산은 만 원쯤입니다', 'claimed_from': 'a', '_inv': inv}, kit)
    assert r.get('data') and r['data']['sku'] == 'G1', r
    r = run({'text': '우유나 두유 중 있는 것', 'claimed_from': 'b', '_inv': inv}, kit)
    assert r.get('data') and r['data']['sku'] == 'G2', r
    inv2 = [U('u3', 'G3', '생수 2L', '음료'), U('u4', 'G4', '맛있는우유', '유제품')]
    r = run({'text': '쌀 5kg 있나요', 'claimed_from': 'c', '_inv': inv2}, kit)
    assert not r.get('data'), r