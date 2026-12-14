def test(run, kit):
    r1 = run({'text': '두부와 콩나물 있나요', 'task_id': 't1'}, kit)
    assert '손두부' in r1['reply'] and '콩나물' in r1['reply'] and '없습니다' in r1['reply'], r1
    r2 = run({'text': '고구마스틱 500g 1개 결제서 주세요. 보내주신 결제했는데 unknown sku 라고 나오네요.', 'task_id': 't2'}, kit)
    assert r2['data']['item'] == 'G010b96aa', r2
    assert r2['data']['checkout_jwt'], r2
    assert 'unknown' not in r2['reply'] and '보내주신' not in r2['reply'], r2
    r3 = run({'text': '치약과 칫솔 있나요', 'task_id': 't3'}, kit)
    assert '재고가 없습니다' in r3['reply'], r3
