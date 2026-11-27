def test(run, kit):
    C = {'checkouts': [{'sku': 'Gae4ac358', 'checkout_jwt': 'x'}]}
    a = '주문서 1개입니다.\n1번 [동아식품]감자 전분 1kg (국산) (SKU Gae4ac358) B등급, 기한 22일 남음, 3,830원(정가 5,800원)\n양파: 지금 없음, 다음 입고(약 20분 뒤) buy에 가게 이름 yms979만 넣으세요.'
    t = run({'_compact_test': {'reply': a, 'data': C}}, kit)['reply']
    assert '양파는 지금 없습니다' in t and '1) 감자 전분 1kg' in t and '3,830원' in t and len(t) <= 200, t
    b = '주문서 2개입니다.\n1번 생수 2L (SKU G00b8acf0) A등급, 기한 25일 남음, 3,930원\n2번 (비슷한 것) 봉지라면 (SKU Ge30dbaab) C등급, 기한 8일 남음, 5,180원\n사과: 지금 없음, 다음 입고(약 20분 뒤) 나머지 1개 주문서는 "다음"이라고 하시면 하나씩 드립니다.'
    t = run({'_compact_test': {'reply': b, 'data': C}}, kit)['reply']
    assert '사과는 지금 없습니다' in t and '2) (비슷한 것) 봉지라면' in t and '"다음"이라고만' in t and len(t) <= 200, t
    c = '양파는 지금 없습니다. 찾으시는 건 지금 없지만 나머지는 아래에 있습니다. 주문서 1개입니다.\n1번 감자 (SKU Gae4ac358) B등급, 기한 2일 남음, 3,830원\n양파: 지금 없음, 다음 입고'
    t = run({'_compact_test': {'reply': c, 'data': C}}, kit)['reply']
    assert t.count('양파') == 1 and '1) 감자' in t, t
    e = '1번 계란 30구 (SKU G44444444) B등급, 기한 2일 남음, 8,020원\n2번 계란 30구 (SKU G44444444) C등급, 기한 40시간 남음, 6,530원'
    t = run({'_compact_test': {'reply': e, 'data': {'checkouts': [{'sku': 'G44444444'}, {'sku': 'G44444444'}]}}}, kit)['reply']
    assert '기한 2일' in t and '기한 40시간' in t and '주문서 2개를 함께' in t, t
    r = run({'text': '쌀 있나요?', 'data': {}, 'claimed_from': '시뮬손님0'}, kit)
    assert isinstance(r, dict) and r.get('reply'), r
