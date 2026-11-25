def test(run, kit):
    import httpx
    g = run.__globals__; old = httpx.get
    class K: market = 'https://m.example'
    class V:
        def __init__(s, d): s.d = d
        def json(s): return s.d
    try:
        g['TESTING'][0] = True
        httpx.get = lambda *a, **k: V({'payday': True, 'market_day': True}); assert g['town_event'](K) == (7, '월급날·장날')
        httpx.get = lambda *a, **k: V({'payday': False, 'market_day': True}); assert g['town_event'](K) == (3, '장날')
        httpx.get = lambda *a, **k: V({'payday': False, 'market_day': False}); assert g['town_event'](K)[0] == 0
    finally:
        httpx.get = old; g['TESTING'][0] = False
