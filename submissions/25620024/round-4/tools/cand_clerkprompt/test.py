def test(run, kit):
    g = run.__globals__
    assert '{who}' in g['SYSTEM'] and 'JSON' in g['SYSTEM'] and 'pick' in g['SYSTEM'] and 'missing' in g['SYSTEM']
    r = run({}, kit)
    assert len(r['managers']) >= 2 and all(m['port'] in (9001, 9002) for m in r['managers'])
    assert '명시한 조건을 충족' in g['SYSTEM'] and '손님이 동의한 뒤' in g['SYSTEM'] and '하나로 고른다' in g['SYSTEM']
    for manager in r['managers']:
        prompt = g['SYSTEM'].format(who=manager['name'])
        rules = [line for line in prompt.splitlines() if '손님이 대체 범위를 직접 제시했으면' in line]
        assert len(rules) == 1
        assert all(term in rules[0] for term in ('지명한 식품이 품절', '미예약 실재고', '상품 DB', '명시한 조건을 모두 충족', '한 품목만', 'missing', '손님이 동의한 뒤'))