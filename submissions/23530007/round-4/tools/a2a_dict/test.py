def test(run, kit):
    import re
    for s in ['사과 2kg 주세요', '계란이랑 시금치 주세요', '쌀 1개랑 계란 3개요']:
        r = run({'_t': s}, kit)
        assert not re.search(r'G[0-9a-f]{8}', r['clean']), r
    r = run({'_t': '과일 재고 확인 수량은 몇 개'}, kit)
    assert '수량' not in r['clean'] and '과일' in r['clean'], r
    r = run({'_t': '쌀 있나요?'}, kit)
    assert r['clean'].startswith('쌀 있나요') and r['reply'] is None, r
    r = run({'_t': 'C등급 빼고 계란 주세요'}, kit)
    assert 'C등급' not in r['clean'] and '계란' in r['clean'], r
    ns = {}
    exec(open('tools/shop_a2a/logic.py', encoding='utf-8').read(), ns)
    out = ns['run']({'text': '쌀 있나요?', 'claimed_from': '시험손님', 'data': None}, kit)
    assert isinstance(out, dict) and out.get('reply'), out
