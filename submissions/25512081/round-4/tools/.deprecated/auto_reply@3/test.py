def test(run, kit):
    r = run({'text': 'G00b8acf0 2개 주세요', 'context_id': 't1', 'claimed_from': 'tester'}, kit)
    assert isinstance(r, dict) and isinstance(r.get('reply'), str)
    r2 = run({'text': '아무거나', 'context_id': 't2'}, kit)
    assert 'reply' in r2
