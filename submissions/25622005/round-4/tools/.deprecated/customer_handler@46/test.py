def test(run, kit):
    r1 = run({'text': '두부와 콩나물 있나요', 'task_id': 't1'}, kit)
    assert 'reply' in r1 and '두부' in r1['reply']
    assert '(참고:' not in r1['reply']
    r2 = run({'text': '고구마스틱 500g 1개 결제서 주세요', 'task_id': 't2'}, kit)
    assert 'data' in r2 and 'checkout_jwt' in r2['data']
    assert r2['data']['sku'] == 'G010b96aa'
    assert r2['data']['price'] == 3246
    r3 = run({'text': '우주선 있나요', 'task_id': 't3'}, kit)
    assert 'data' not in r3 and '없습니다' in r3['reply']
    r4 = run({'text': '조금 깎아주세요', 'task_id': 't4'}, kit)
    assert r4.get('defer') is True
