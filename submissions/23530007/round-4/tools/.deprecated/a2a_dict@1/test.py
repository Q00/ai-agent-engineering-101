def test(run, kit):
    r = run({'_t': '과일 재고 확인 수량은 몇 개'}, kit)
    assert '수량' not in r['clean'] and '재고' not in r['clean'] and '과일' in r['clean'], r
    assert run({'_t': '세탁세제 있나요'}, kit)['reply']
    r = run({'_t': '쌀 있나요?'}, kit)
    assert r['clean'] == '쌀 있나요?' and r['reply'] is None, r
    assert run({'_t': '재고'}, kit)['clean'] == '재고'
