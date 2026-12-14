def test(run, kit):
    r = run({'text': 'G00b8acf0 생수 두 팩은 필요 없고 한 팩만 주세요', 'claimed_from': 'test'}, kit)
    assert isinstance(r, dict) and r.get('state') == 'completed'
    assert isinstance(r.get('reply'), str) and r['reply'].strip()
    d = r.get('data')
    if d:
        assert set(d.keys()) == {'checkout_jwt', 'checkout_jwts'}
        assert len(d['checkout_jwts']) == 1
        assert '드릴 수 없' not in r['reply']
