def test(run, kit):
    r = run({'_t': '과일 재고 확인 수량은 몇 개'}, kit)
    assert '수량' not in r['clean'] and '과일' in r['clean'], r
    r = run({'_t': '쌀 있나요?'}, kit)
    assert r['clean'].startswith('쌀 있나요') and r['reply'] is None, r
    assert run({'_t': '재고'}, kit)['clean'] == '재고'
    r = run({'_t': 'C등급 빼고 계란 주세요'}, kit)
    assert 'C등급' not in r['clean'] and '계란' in r['clean'], r
    r = run({'_t': '장보기 목록:\n- 우유\n- 계란'}, kit)
    assert '\n' in r['clean'], r
