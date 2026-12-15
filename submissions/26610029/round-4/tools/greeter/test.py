def test(run, kit):
    r = run({'text': '안녕하세요', 'claimed_from': 't'}, kit)
    assert 'reply' in r
    return True
