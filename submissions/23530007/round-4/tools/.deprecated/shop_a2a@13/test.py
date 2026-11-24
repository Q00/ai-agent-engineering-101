import time

def test(run, kit):
    now = time.time()
    exp = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 30 * 3600))
    U = [{'unit': 'u1', 'sku': 'Gtest001', 'name': '제주 감귤 1kg', 'category': '식품/신선과일', 'list_price': 10000, 'kind': 'food', 'cost': 5000, 'supplied_at': now - 3600, 'expires_at': exp, 'grade': 'A', 'cert': {'grade': 'A'}}]
    sh = {'Gtest001': 48}
    r = run({'text': '제주 감귤 있나요?', 'claimed_from': 'tA', '_units': U, '_shelf': sh, '_sess': {}}, kit)
    assert r.get('reply'), r
    assert '찾으시는 건 지금 없지만' not in r['reply'], r
    r2 = run({'text': '과일 좀 있나요?', 'claimed_from': 'tB', '_units': U, '_shelf': sh, '_sess': {}}, kit)
    assert r2.get('reply'), r2
    ns = {}
    exec(open('tools/a2a_match/logic.py', encoding='utf-8').read(), ns)
    f = ns['m_find']('과일 좀 있나요?', {}, U)
    if f.get('similar') and r2.get('data'):
        assert r2['reply'].startswith('찾으시는 건 지금 없지만 같은 종류로 이것이 있습니다.'), r2
    r3 = run({'text': '노트북 고장났어요', 'claimed_from': 'tC', '_units': U, '_shelf': sh, '_sess': {}}, kit)
    assert r3.get('defer') is True, r3
