import time
def test(f, k):
    u = dict(unit='i1',sku='I',name='시금치',category='채소',grade='C',cost=1000,expires_at=time.time()+9e3)
    r = f(dict(_inventory=[u]), k)
    assert r.get('chars') <= 300 and '시금치 C 약2시간 300' in r.get('description')