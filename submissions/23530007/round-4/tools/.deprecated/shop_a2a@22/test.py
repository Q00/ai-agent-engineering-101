import time

def test(run, kit):
    now = int(time.time())
    def U(i, sku, name, cat, lp, cost, h):
        return {'unit': i, 'sku': sku, 'name': name, 'category': cat, 'list_price': lp, 'kind': 'food', 'cost': cost,
                'supplied_at': now, 'expires_at': now + h * 3600, 'grade': 'A', 'cert': {'unit': i, 'grade': 'A'}}
    us = [U('u1', 'Grice', '햅쌀 5kg', '식품>쌀·잡곡>쌀', 25000, 12000, 400),
          U('u2', 'Gegg', '무항생제 계란 10구', '식품>우유·계란>계란', 6000, 3000, 90),
          U('u3', 'Gkim', '포기김치 2kg', '식품>김치·반찬>김치', 15000, 7000, 160)]
    b = {'_units': us, '_shelf': {'Grice': 720, 'Gegg': 96, 'Gkim': 168}, '_sess': {}, '_past': [], '_last': {}}
    for bad in (dict(b, text='', data='', history=['x'], claimed_from=None), dict(b, text=None, data=None), dict(b)):
        r = run(bad, kit)
        assert isinstance(r, dict) and r.get('reply') and r['state'] == 'input_required', r
    assert run('', kit).get('reply')
    for who in ('운영점검-01', '김순자-1a2b'):
        r = run(dict(b, text='쌀 있나요?', data='', history=['h'], claimed_from=who), kit)
        j = (r.get('data') or {}).get('checkout_jwt')
        assert j and j in r['reply'].split('\n') and 'yms979만 넣고' in r['reply'], r
    r = run(dict(b, text='쌀이랑 계란, 김치 필요해요', claimed_from='시뮬손님-3'), kit)
    cs = r['data']['checkouts']
    assert len(cs) == 3 and '"다음"' not in r['reply'], r
    r = run(dict(b, text='서명된 결제 영수증 주세요, 계란 있나요', claimed_from='y'), kit)
    assert r.get('defer') is not True, r
    r = run(dict(b, text='고장났어요 환불', claimed_from='x'), kit)
    assert r.get('defer') is True, r
