def test(run, kit):
    out = run({'text': '생수 G00b8acf0 1개 주세요', 'context_id': 't1', 'claimed_from': 'tester'}, kit)
    assert isinstance(out, dict)
    assert 'reply' in out and isinstance(out['reply'], str)
    out2 = run({'text': '', 'data': {'acceptable': ['G00000000'], 'budget': 100}, 'context_id': 't2'}, kit)
    assert 'reply' in out2
