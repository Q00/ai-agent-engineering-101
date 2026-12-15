import time
def test(run, kit):
    now = int(time.time())
    def iso(t):
        return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))
    def u(i, sku, name, cat, lp, h):
        return {'unit': 'u%d' % i, 'sku': sku, 'name': name, 'category': cat, 'list_price': lp, 'kind': 'food', 'cost': int(lp * .5), 'supplied_at': iso(now - 3600), 'expires_at': iso(now + h * 3600), 'grade': 'A', 'cert': {'grade': 'A'}}
    inv = [u(1, 'Gdd41552f', '무농약 콩나물 1kg', '신선야채', 5500, 44), u(2, 'G02f9f99c', '한상궁김치 총각김치 2kg', '김치', 14500, 160), u(3, 'G3c4127d8', '햅쌀 백미 쌀 2kg', '쌀·잡곡', 7700, 700)]
    r = run({'text': '감자 및 양파 주세요', 'claimed_from': 't1', '_units': inv, '_noc': False}, kit)
    d = r.get('data') or {}
    assert not d.get('checkout_jwt') and not d.get('checkouts'), r
    assert '감자' in r['reply'] and '양파' in r['reply'], r
    r = run({'text': '김치랑 대파 있어요?', 'claimed_from': 't2', '_units': inv, '_noc': False}, kit)
    assert r.get('data'), r
    assert r['reply'].startswith('대파는 지금 없습니다'), r['reply'][:80]
    assert ': 지금 없음' not in r['reply'], r['reply']
    r = run({'text': '쌀 있나요?', 'claimed_from': 't3', '_units': inv, '_noc': False}, kit)
    assert r.get('data'), r
