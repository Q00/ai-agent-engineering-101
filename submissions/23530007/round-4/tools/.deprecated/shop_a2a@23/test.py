import time

def test(run, kit):
    now = int(time.time())
    def U(i, sku, name, cat, lp, cost, h):
        return {'unit': i, 'sku': sku, 'name': name, 'category': cat, 'list_price': lp, 'kind': 'food', 'cost': cost,
                'supplied_at': now, 'expires_at': now + h * 3600, 'grade': 'A', 'cert': {'unit': i, 'grade': 'A'}}
    us = [U('u1', 'Grice', '햅쌀 5kg', '식품>쌀·잡곡>쌀', 25000, 12000, 400),
          U('u2', 'Gegg', '무항생제 날계란 20구', '식품>우유·계란>계란', 9000, 4000, 90),
          U('u4', 'Geg6', '대란 계란 60구', '식품>우유·계란>계란', 24000, 11000, 90),
          U('u3', 'Gkim', '포기김치 2kg', '식품>김치·반찬>김치', 15000, 7000, 160)]
    b = {'_units': us, '_shelf': {'Grice': 720, 'Gegg': 96, 'Geg6': 96, 'Gkim': 168}, '_sess': {}, '_past': [], '_last': {}, '_nx': {}}
    for bad in (dict(b, text='', data=''), dict(b, text=None, data=None)):
        assert run(bad, kit)['state'] == 'input_required'
    r = run(dict(b, text='쌀 있나요?', claimed_from='김순자-1'), kit)
    assert r['data'].get('checkout_jwt') and 'eyJ' not in r['reply'] and 'yms979만 넣으세요' in r['reply'], r
    r = run(dict(b, text='계란 있나요?', claimed_from='박-2'), kit)
    assert r['data'].get('sku') == 'Gegg', r
    r = run(dict(b, text='쌀이랑 계란, 김치 필요해요', claimed_from='시뮬손님-3'), kit)
    assert len(r['data']['checkouts']) == 1 and 'eyJ' not in r['reply'] and '다음' in r['reply'], r
    j1 = r['data']['checkout_jwt']
    r = run(dict(b, text='다음', claimed_from='시뮬손님-3'), kit)
    assert r['data'].get('checkout_jwt') and r['data']['checkout_jwt'] != j1 and 'eyJ' not in r['reply'], r
    r = run(dict(b, text='고장났어요 환불', claimed_from='x'), kit)
    assert r.get('defer') is True, r
