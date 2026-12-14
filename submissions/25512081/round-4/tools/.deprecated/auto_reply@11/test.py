def test(run, kit):
    out = run({'text': 'G00b8acf0 1개 주세요', 'context_id': 't1', 'claimed_from': 'tester'}, kit)
    assert isinstance(out, dict)
    assert 'reply' in out and out.get('state') in ('completed', 'input_required', 'rejected')
    out2 = run({'text': '', 'data': {'acceptable': ['Gzzzzzzzz'], 'budget': 100}, 'context_id': 't2'}, kit)
    assert 'reply' in out2
    return True
