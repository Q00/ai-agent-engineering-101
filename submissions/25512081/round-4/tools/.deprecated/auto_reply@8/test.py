def test(run, kit):
    out = run({'text': 'G00b8acf0 한 개 주세요', 'context_id': 'tt-v8'}, kit)
    assert isinstance(out, dict)
    assert 'reply' in out and isinstance(out['reply'], str)
    assert out.get('state') in ('completed', 'input_required', 'rejected')
    out2 = run({'text': '아무거나 있나요', 'context_id': 'tt-v8b', 'data': {'acceptable': ['Gzzzzzzz'], 'budget': 1}}, kit)
    assert 'reply' in out2
