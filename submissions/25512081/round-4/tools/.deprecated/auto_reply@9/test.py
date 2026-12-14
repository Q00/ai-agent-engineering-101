def test(run, kit):
    out = run({'text': 'G00b8acf0 1개 있나요', 'context_id': 'test1', 'claimed_from': 'tester'}, kit)
    assert isinstance(out, dict)
    assert 'reply' in out and out.get('state') in ('completed', 'input_required', 'rejected')
    out2 = run({'text': '아무 물건', 'data': {'sku': 'Gnonexist0'}, 'context_id': 'test2'}, kit)
    assert 'reply' in out2
