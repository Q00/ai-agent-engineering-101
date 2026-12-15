def test(run, kit):
    result = run({}, kit)
    assert result['published'] is False
    card = result['card']
    assert '선택한 등급' in card['description']
    assert '보증 0시간' in card['description']
    skill = card['skills'][0]
    assert skill['id'] == 'shop'
    assert 'SKU 등급 가격원 구매' in skill['description']
