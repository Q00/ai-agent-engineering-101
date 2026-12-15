def test(run, kit):
    r = run({'text': '안녕하세요 품목 문의'}, kit)
    assert r.get('defer') is True
