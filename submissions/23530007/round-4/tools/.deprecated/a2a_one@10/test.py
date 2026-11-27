import time

def test(run, kit):
    now = time.time()
    def u(i, sku, name, cat, lp):
        return {'unit': 'u%d' % i, 'sku': sku, 'name': name, 'category': cat, 'list_price': lp, 'kind': 'food', 'cost': int(lp * 0.5),
                'supplied_at': now - 600, 'expires_at': now + 90 * 3600, 'grade': 'A', 'cert': {'unit': 'u%d' % i, 'grade': 'A'}}
    units = [u(1, 'Gab7c8b3d', '무항생제 계란 10구', '우유·계란·요거트', 6000), u(2, 'Gaa000001', '서울우유 1L', '우유·계란·요거트', 3500), u(3, 'Gaa000002', '총각김치 1kg', '김치·반찬', 9000)]
    nx, last = {}, {}
    r = run({'text': '계란하고 우유 주세요', 'claimed_from': '시험손님1', '_units': units, '_nx': nx, '_last': last}, kit)
    d = r.get('data') or {}
    assert len(d.get('checkouts') or []) == 1, r
    assert 'eyJ' not in r['reply'], r['reply']
    assert '"다음"이라고 하시면' in r['reply'], r['reply']
    assert '계란' in str(d.get('name')), d.get('name')
    r2 = run({'text': '다음', 'claimed_from': '시험손님1', '_units': units, '_nx': nx, '_last': last}, kit)
    d2 = r2.get('data') or {}
    assert len(d2.get('checkouts') or []) == 1, r2
    assert '우유' in str(d2.get('name')), r2
    assert 'eyJ' not in r2['reply']
    assert run({'_norm_test': '장보기 목록:\n- 쌀\n- 계란'}, kit)['text'] == '쌀, 계란'
