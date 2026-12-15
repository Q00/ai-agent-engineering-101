import time
def test(run, kit):
    t = time.time()
    def U(i, sku, nm, cat, lp, cost, sup):
        return {'unit': i, 'sku': sku, 'name': nm, 'category': cat, 'list_price': lp, 'kind': 'food', 'cost': cost, 'supplied_at': sup, 'expires_at': t + 20 * 86400, 'grade': 'A', 'cert': {}}
    rice = [U('r1', 'G0a1b2c3d', '햅쌀 5kg', '식품>쌀·잡곡>쌀', 25000, 8000, t - 900)]
    sh = {'G0a1b2c3d': 720, 'G9e8d7c6b': 720}
    base = {'claimed_from': 'tst', '_units': rice, '_shelf': sh}
    def go(text, **k):
        a = dict(base); a.update({'text': text, '_sess': {}}); a.update(k)
        return run(a, kit)
    p0 = go('쌀 있나요?', _past=[])['data']['price']
    pc = go('쌀 있나요?', _past=[['a', 'b']] * 3, _marm=0)['data']['price']
    r1 = go('쌀 있나요?', _past=[['a', 'b']] * 3, _marm=1)
    assert pc == p0 and r1['data']['price'] < p0 and '단골 가격' in r1['reply'], (p0, pc, r1)
    hi = [U('r2', 'G0a1b2c3d', '햅쌀 5kg', '식품>쌀·잡곡>쌀', 25000, 19000, t - 900)]
    ph = go('쌀 있나요?', _units=hi, _past=[['a', 'b']] * 3, _marm=1)['data']['price']
    assert ph >= 19000 * 1.08 + 200, ph
    L = []
    r = go('내일도 계란 필요해요', _past=[['a', 'b']] * 3, _marm=0, _res=L)
    assert '맡아 두겠습니다' in r['reply'] and L and L[0]['item'] == '계란', (r['reply'], L)
    egg = rice + [U('e1', 'G9e8d7c6b', '무항생제 계란 10구', '식품>우유·계란>계란', 6000, 3000, t + 5)]
    L[0]['t'] = t - 60
    r = go('안녕하세요', _units=egg, _past=[['a', 'b']] * 3, _marm=0, _res=L)
    assert r['reply'].startswith('예약하신 계란') and r['data']['sku'] == 'G9e8d7c6b', r
