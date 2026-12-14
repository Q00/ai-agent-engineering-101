def test(run, kit):
    r1 = run({'text': '두부와 콩나물 있나요'}, kit)
    assert '손두부' in r1['reply'] and '콩나물' in r1['reply'] and '재고가 없습니다' in r1['reply'], r1
    r2 = run({'text': '고구마스틱 500g 1개 결제서 주세요', 'task_id': 'task-123'}, kit)
    assert r2['state'] == 'completed' and '고구마스틱' in r2['reply'] and '주세' not in r2['reply'], r2
    assert r2['data']['sku'] == 'G010b96aa' and r2['data']['checkout_jwt'], r2
    r3 = run({'text': '없는물건 주세요'}, kit)
    assert '재고가 없습니다' in r3['reply'], r3
