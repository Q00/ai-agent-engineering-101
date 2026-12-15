def test(run, kit):
    r = run({'text': '테스트', 'data': {}}, kit)
    assert isinstance(r, dict), r
