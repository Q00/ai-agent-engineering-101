import time, datetime
def test(run, kit):
    now = time.time()
    iso = lambda t: datetime.datetime.utcfromtimestamp(t).isoformat() + 'Z'
    def mk(i, s, n, c, lp, h):
        return {'unit': 'u%d' % i, 'sku': s, 'name': n, 'category': c, 'list_price': lp, 'kind': 'food', 'cost': int(lp * 0.5), 'supplied_at': iso(now - 3600), 'expires_at': iso(now + h * 3600), 'grade': 'A', 'cert': {'unit': 'u%d' % i}}
    U = [mk(1, 'G0467ce40', '햅쌀 5kg', '쌀·잡곡', 25000, 700), mk(2, 'Gab7c8b3d', '무항생제 계란 20구', '우유·계란·요거트', 9000, 90), mk(3, 'G11111111', '감자 전분 1kg', '양념·장·식용유', 5000, 700), mk(4, 'G22222222', '두부 300g', '두부·콩나물', 3500, 23)]
    A = lambda t: run({'text': t, 'claimed_from': '시험손님', '_units': U, '_shelf': {}, '_sess': {}, '_last': None, '_pe': {}}, kit)
    r = A('쌀 있나요?')
    assert r.get('data'), r
    r = A('계란이랑 망고 주세요')
    assert r.get('data') and '망고' in r['reply'] and '없음' in r['reply'], r
    r = A('감자 있나요?')
    assert 'G11111111' not in str(r.get('data') or ''), r
    r = A('전부 살게요')
    assert not str(r.get('reply')).startswith('죄송합니다, 찾으시는'), r
