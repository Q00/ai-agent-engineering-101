def test(run, kit):
    r = run({'text': ''}, kit)
    assert isinstance(r, dict) and 'reply' in r and r.get('state') in ('input_required', 'completed', 'rejected')
    r2 = run({'text': 'x', 'data': {'checkout_id': 'co-does-not-exist', 'receipt': {'shop': 'nobody'}}}, kit)
    assert isinstance(r2, dict) and r2.get('state') == 'rejected'
    r3 = run({'text': 'x', 'data': {'checkout_id': 'co-does-not-exist', 'receipt': 'bad'}}, kit)
    assert r3.get('state') == 'rejected'
    return True
