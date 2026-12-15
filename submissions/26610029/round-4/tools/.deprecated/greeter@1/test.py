def test(run, kit):
    r = run({'text': '안녕하세요'}, kit)
    assert r['reply']
    assert run({'text': '가격이 얼마예요'}, kit).get('defer') is True
