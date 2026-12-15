def test(run, kit):
    r = run({'text': '', 'data': {}}, kit)
    assert isinstance(r, dict) and 'reply' in r
    r2 = run({'text': 'x', 'data': {'checkout_id': 'co-none', 'receipt': {'shop': 'x'}}}, kit)
    assert r2.get('state') != 'completed'
    return True
