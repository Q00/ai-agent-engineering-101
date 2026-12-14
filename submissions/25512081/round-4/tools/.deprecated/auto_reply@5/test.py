def test(run, kit):
    r = run({'text': '생수 G00b8acf0 1개 주세요', 'context_id': 't1', 'claimed_from': 'tester'}, kit)
    assert isinstance(r, dict)
    assert r.get('reply')
    assert r.get('state') in ('completed', 'input_required', 'rejected')
    r2 = run({'text': 'hello', 'data': {'sku': 'Gzzzzzzzz'}, 'context_id': 't2'}, kit)
    assert r2.get('reply')
