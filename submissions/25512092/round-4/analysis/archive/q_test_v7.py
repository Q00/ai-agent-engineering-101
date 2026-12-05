import time
def test(f, k):
    v = dict(unit='q1', sku='Q', name='사과 2kg', grade='A', cost=1000, list_price=3000)
    u = dict(v, unit='q2', grade='C', expires_at=time.time() + 9e3)
    w = dict(v, unit='q3', sku='R', name='총각김치 소비기한 7일')
    x = dict(v, unit='q4', sku='G', name='잘구워진 구운계란')
    def F(q, **z):
        return f(dict(dict(customer_key='D', _voc='삼겹살', _inventory=[v, u, w, x]), query=q, **z), k)
    def P(q, p, **z):
        assert F(q, **z)['price'] == p
    r = F('사과')
    assert r['price'] == 1390 and r['grade'] == 'A' and '임박 특가 300원' in r['say'] and '바로 결제서' in r['say']
    P('사과 싼 거', 300)
    assert F('A등급 사과')['grade'] == 'A' and '임박 특가' not in F('사과, 임박 말고')['say']
    assert not F('사과 25시간 이하 제외', _inventory=[u])['ok']
    P('사과, 임박 말고', 5000, _med={'Q': [5000, 9]})
    P('사과', 4850, _inventory=[dict(v, grade='B')], _med={'Q': [5000, 9]})
    P('사과', 2533, _inventory=[dict(v, cost=2000)], _med={'Q': [2000, 9]})
    P('사과', 10213, _inventory=[dict(v, cost=9000)], _med={'Q': [5000, 9]})
    for m in [{'Q': [5000, 4]}, [1, 2], {'Q': 5000}, {'Q': ['x', 9]}]:
        P('사과, 임박 말고', 1390, _med=m)
    for q in ['소비기한 알려주세요', '구워 먹을 삼겹살']:
        assert not F(q)['ok']
    r = F('배추김치 2kg 등급')
    assert not r['ok'] and '없습니다' in r['say']
    assert '총각' not in F('김치, 총각김치 말고', _inventory=[w, u])['say']
