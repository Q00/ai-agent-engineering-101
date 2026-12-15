def test(run, kit):
    out = run({}, kit)
    assert isinstance(out, dict) and 'reply' in out
    bad = run({'text': 'x', 'data': {'checkout_id': 'co-none', 'receipt': {}}}, kit)
    assert isinstance(bad, dict) and bad.get('state') == 'rejected'
    return True
