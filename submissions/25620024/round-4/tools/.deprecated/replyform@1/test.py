def test(run, kit):
    g = run.__globals__
    o = {'name': '한계란 유정란 20구', 'claim': 'B', 'warranty_hours': 24, 'promo': False}
    c = {'t': '계란', 'now': 0, 'args': {'claimed_from': '운영자-점검'}, 'lines': [], 'dry': True, 'next_open': None, 'd': {'advice': '냉장 보관하세요.'},
         'missing': ['두부'], 'options': [o], 'body': ['- 견적 줄'], 'any_event': [], 'vip': None, 'nth': 5, 'rpct': 0, 'bought': 0, 'epct': 0, 'ename': '',
         'clines': ['최규환님, 환불해 드렸습니다.'], 'cnotes': [], 'cseen': set()}
    g['TESTING'][0] = True
    try: r = g['compose'](c)
    finally: g['TESTING'][0] = False
    assert r.startswith('최규환님, 환불해 드렸습니다.')                              # what we owe this customer comes first
    assert '- 견적 줄' in r and '두부: 지금 재고에 없습니다' in r and '냉장 보관하세요.' in r and '보증은 구매 후 24시간' in r and 'buy에 가게 이름' in r
