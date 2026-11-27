import time

def test(run, kit):
    now = int(time.time())
    def U(i, sku, name, cat, lp, cost, h):
        return {'unit': i, 'sku': sku, 'name': name, 'category': cat, 'list_price': lp, 'kind': 'food', 'cost': cost,
                'supplied_at': now, 'expires_at': now + h * 3600, 'grade': 'A', 'cert': {'unit': i, 'grade': 'A'}}
    us = [U('u1', 'Grice', '햅쌀 5kg', '식품>쌀·잡곡>쌀', 25000, 12000, 400),
          U('u2', 'Gegg', '무항생제 계란 10구', '식품>우유·계란>계란', 6000, 3000, 90),
          U('u3', 'Gkim', '포기김치 2kg', '식품>김치·반찬>김치', 15000, 7000, 160)]
    sh = {'Grice': 720, 'Gegg': 96, 'Gkim': 168}
    nx = {}
    b = {'_units': us, '_shelf': sh, '_sess': {}, '_past': [], '_nx': nx}
    for who in ('운영점검-01', '김순자-1a2b'):
        r = run(dict(b, text='쌀 있나요?', claimed_from=who), kit)
        assert (r.get('data') or {}).get('checkout_jwt') and 'yms979만 넣으세요' in r['reply'], r
    r = run(dict(b, text='쌀이랑 계란, 김치 필요해요', claimed_from='시뮬손님-3'), kit)
    assert len(r['data']['checkouts']) == 1 and '"다음"' in r['reply'], r
    r = run(dict(b, text='다음', claimed_from='시뮬손님-3'), kit)
    assert r['data'].get('checkout_jwt') and '2번' in r['reply'], r
    r = run(dict(b, text='서명된 결제 영수증 주세요, 계란 있나요', claimed_from='y'), kit)
    assert r.get('defer') is not True, r
    r = run(dict(b, text='고장났어요 환불', claimed_from='x'), kit)
    assert r.get('defer') is True, r
