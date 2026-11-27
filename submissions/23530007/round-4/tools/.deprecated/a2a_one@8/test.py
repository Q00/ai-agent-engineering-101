def test(run, kit):
    M = lambda t, r: run({'_miss_test': {'text': t, 'reply': r}}, kit)['miss']
    N = lambda t: run({'_norm_test': t}, kit)['text']
    assert M('안녕하세요, 우유 있나요?', '1) 우유 A등급') == [], M('안녕하세요, 우유 있나요?', '1) 우유')
    assert M('오늘 저녁 김치찌개 하려고 하는데 김치랑 대파 있나요?', '1) 김치 B등급') == ['대파']
    assert M('고등어랑 가자미 각각 하나씩이요. 서명된 결제 영수증도 부탁드려요', '1) 가자미') == ['고등어']
    assert M('콩나물/시금치/망고', '1) 콩나물 2) 시금치') == ['망고']
    n = N('SKU G0011e806 이랑 G36ca7485 주세요')
    assert 'G0011e806' in n and 'G36ca7485' in n and ',' in n, n
    assert N('감자 및 양파').count(',') == 1
    n = N('장보기 목록:\n- 우유\n- 계란\n- 사과')
    assert n.count(',') == 2 and '사과' in n and '목록' not in n, n
    n = N('고등어랑 가자미 각각 하나씩이요. 서명된 결제 영수증도 부탁드려요')
    assert '영수증' not in n and '가자미' in n, n
    assert N('콩나물/시금치/망고').count(',') == 2
    r = run({'text': '쌀 있나요?', 'claimed_from': '시험손님-a1', '_nx': {}, '_last': {}}, kit)
    assert isinstance(r, dict) and r.get('reply'), r
