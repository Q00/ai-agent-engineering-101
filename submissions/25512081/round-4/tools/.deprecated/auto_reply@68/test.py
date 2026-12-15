def test(run, kit):
    r = run({'text': '안녕하세요 쌀 있나요'}, kit)
    assert r == {'defer': True}
    return True
