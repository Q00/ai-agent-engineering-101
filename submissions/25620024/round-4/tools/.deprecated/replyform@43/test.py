def test(run, kit):
    g=run.__globals__; o={'name':'국산 콩나물 300g','price':12345,'claim':'B','hours_left':23,'warranty_hours':24}
    c={'args':{'claimed_from':'운영자-점검'},'options':[o],'body':['- 기존 견적'],'lines':[],'d':{},'rpct':0}
    assert '콩나물 300g' in g['compose'](c)
    c['args']['required_grade']='A'; assert '예약과 결제서를 만들지 않았습니다' in g['compose'](c)
    c={'args':{'requested_sku':'other'},'options':[dict(o,sku='x')],'body':[]}; assert '일치하지 않습니다' in g['compose'](c)
    L = [{'name': '취나물 200g', 'grade': 'B', 'units': [{'hours': 100, 'price': 2300}]}, {'name': '햅쌀 5kg', 'grade': 'A', 'units': [{'hours': 700, 'price': 19000}] * 2},
         {'name': '시금치 1kg', 'grade': 'C', 'units': [{'hours': 5, 'price': 1000}]}]
    r = g['compose']({'args': {}, 'options': [], 'body': [], 'lines': L, 'missing': ['무쳐 먹을 나물'], 't': '무쳐 먹을 나물 있나요'})
    assert r.startswith('무쳐 먹을 나물: 지금 재고에 없습니다') and '취나물 200g' in r and '2,300크레딧' in r and '햅쌀' not in r and '시금치' not in r
    r = g['compose']({'args': {}, 'options': [], 'body': [], 'lines': L, 'missing': ['말티즈 사료'], 't': '말티즈 사료 급해요'})
    assert '지금 재고에 없습니다' in r and '같은 쓰임' not in r                      # nothing of the same use: nothing is pushed
    r = g['compose']({'args': {}, 'options': [], 'body': [], 'lines': L, 'missing': ['사리곰탕 10봉'], 't': '둘이 한 끼 먹을 용도예요'})
    assert '햅쌀 5kg' in r and '재고 2개' in r
    assert '오늘·내일' in g['compose']({'args': {}, 'options': [dict(o, claim='C', hours_left=7)], 'body': []}) and '오늘·내일' not in g['compose']({'args': {}, 'options': [dict(o, claim='C', hours_left=200)], 'body': []})
    assert '지금 드릴 수 있는 것' in g['compose']({'args': {}, 'options': [], 'body': [], 'lines': L, 'missing': []})
    cond = "자반고등어은(는) 지금 기한 임박 떨이만 있습니다: C등급 · 남은 8시간 · 3,102크레딧. 오늘 안에 드실 거면 '떨이로 주세요'라고 말씀해 주세요."
    assert g['compose']({'args': {}, 'options': [], 'body': [], 'lines': L, 'missing': [], 'd': {'advice': cond}}) == cond
    assert '지금 드릴 수 있는 것' in g['compose']({'args': {}, 'options': [], 'body': [], 'lines': L, 'missing': [], 'd': {'advice': '손님께 귀리를 권하세요'}})
    assert g['compose']({'args': {}, 'options': [o], 'body': [], 'd': {'advice': cond}}).count('떨이만 있습니다') == 1
    g['match_lines'] = lambda text, lines: {i: [(1, x)] for i, x in enumerate(lines) if x['name'][:2] in text}
    r = g['compose']({'args': {}, 'options': [], 'body': [], 'lines': L, 'missing': [], 't': '시금치 있나요', 'd': {'intent': 'buy'}})
    assert r.startswith('말씀하신 품목의 지금 재고입니다') and '시금치 1kg · 인증 등급 C · 남은 기한 약 5시간 · 1,000크레딧' in r and '햅쌀' not in r
    r = g['compose']({'args': {}, 'options': [], 'body': [], 'lines': L, 'missing': [], 't': '가족이 먹을 사과 찾아요', 'd': {'intent': 'browse'}})
    assert r == '찾으시는 품목은 지금 진열에 없습니다.'
    r = g['compose']({'args': {}, 'options': [], 'body': [], 'lines': L, 'missing': [], 't': '둘이 한 끼 먹을 라면 주세요', 'd': {'intent': 'buy'}})
    assert r.startswith('찾으시는 품목은 지금 진열에 없습니다.') and '햅쌀 5kg' in r
    assert '지금 드릴 수 있는 것' in g['compose']({'args': {}, 'options': [], 'body': [], 'lines': L, 'missing': [], 't': '안녕하세요', 'd': {'intent': 'chat'}})
    del g['match_lines']
    g['bundle_price'] = lambda u: max(int(u['floor']), int(u['price'] * 0.85))
    import re; g['NO_C'] = re.compile(r'C\s*등급[이은만도]?\s*(안|제외)')   # match's rule, which shopagent loads beside this tool
    CL = L + [{'sku': 'egg', 'name': '계란 20구', 'grade': 'C', 'units': [{'hours': 60, 'price': 5000, 'floor': 3500}]}, {'sku': 'kim', 'name': '총각김치 2kg', 'grade': 'C', 'units': [{'hours': 5, 'price': 2000, 'floor': 1000, 'clear': True}]}]
    eggB = dict(o, name='계란 20구', item='egg', claim='B')
    r = g['compose']({'args': {}, 'options': [eggB], 'body': [], 'lines': CL, 't': '계란 주세요'})
    assert "같이 사시면" in r and "계란 20구 C등급도 주세요" in r and '남은 기한 약 60시간' in r and '4,250크레딧' in r
    assert '같이 사시면' not in g['compose']({'args': {}, 'options': [eggB], 'body': [], 'lines': CL, 't': '계란 주세요. C등급은 안 삽니다'})
    assert '같이 사시면' not in g['compose']({'args': {'history': [{'text': '같이 사시면: ...'}]}, 'options': [eggB], 'body': [], 'lines': CL, 't': '계란'})
    assert '같이 사시면' not in g['compose']({'args': {}, 'options': [dict(eggB, claim='C', hours_left=60)], 'body': [], 'lines': CL, 't': '계란'})
    assert '같이 사시면' not in g['compose']({'args': {}, 'options': [dict(o, name='총각김치 2kg', item='kim', claim='A')], 'body': [], 'lines': CL, 't': '김치'})   # clearance C is not in it
    RL = L + [{'sku': 'rice', 'name': '햅쌀 5kg', 'grade': 'C', 'units': [{'hours': 240, 'price': 12000, 'floor': 8000}]}, {'sku': 'kong', 'name': '콩나물 1kg', 'grade': 'C', 'units': [{'hours': 30, 'price': 2000, 'floor': 1400}]}]
    assert '같이 사시면' not in g['compose']({'args': {}, 'options': [eggB], 'body': [], 'lines': RL, 't': '계란 주세요'})          # rice is not eggs
    assert "콩나물 1kg C등급도 주세요" in g['compose']({'args': {}, 'options': [dict(o, name='취나물 200g', item='chwi', claim='B')], 'body': [], 'lines': RL, 't': '취나물'})
    del g['bundle_price'], g['NO_C']