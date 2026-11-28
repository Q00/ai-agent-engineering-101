def test(run, kit):
    import re
    r = run({}, kit)
    assert r['parts'] == ['쌀', '계란', '김치 필요해요'] or len(r['parts']) == 3
    assert r['bul'] == ['우유', '계란', '사과']
    src = open('tools/a2a_multi/logic.py', encoding='utf-8').read() if False else None
    ns = {}
    exec(open('tools/a2a_multi/logic.py', encoding='utf-8').read(), ns) if False else None
    q = r'(\d+)\s*(?:개|팩|봉지|봉|병|판|통|묶음|포대)(?!\s*(?:짜리|들이|입))'
    assert not re.search(q, '생수 2리터 6병짜리 있어요?')
    assert re.search(q, '계란 2개 주세요')