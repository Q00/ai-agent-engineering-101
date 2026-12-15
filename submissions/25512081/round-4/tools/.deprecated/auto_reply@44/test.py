def test(run, kit):
    r = run({'text': '계란은 구매하지 않겠습니다. 두부 있나요?'}, kit)
    assert isinstance(r, dict) and 'reply' in r
    for o in (r.get('data') or {}).get('offers', []) or []:
        assert '계란' not in str(o.get('name', '')) and '달걀' not in str(o.get('name', ''))
