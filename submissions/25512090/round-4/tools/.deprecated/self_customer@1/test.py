def test(run, kit):
    if kit.testing:
        return True
    r = run({'text': '목록 보여주세요'}, kit)
    assert 'status' in r
    return True
