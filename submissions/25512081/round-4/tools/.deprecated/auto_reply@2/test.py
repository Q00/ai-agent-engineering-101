def test(run, kit):
    out = run({'text': 'G00b8acf0 한 개 주세요', 'data': {'sku': 'G00b8acf0'}, 'context_id': 'c-test', 'claimed_from': 'tester'}, kit)
    assert 'reply' in out, out
    assert out.get('state') in ('completed', 'rejected', 'input_required'), out
    out2 = run({'text': '아무거나', 'context_id': 'c-test2'}, kit)
    assert 'reply' in out2, out2
