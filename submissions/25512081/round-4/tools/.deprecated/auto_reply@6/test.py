def test(run, kit):
    r = run({'text': 'G00b8acf0 한 개 주세요', 'context_id': 'tt-forge'}, kit)
    assert isinstance(r, dict) and 'reply' in r
    r2 = run({'text': '취나물 있나요', 'context_id': 'tt-forge2'}, kit)
    assert isinstance(r2, dict) and 'reply' in r2
    return True
