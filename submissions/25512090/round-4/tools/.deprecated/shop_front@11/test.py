def test(run, kit):
    out = run({'text': '안녕하세요'}, kit)
    assert isinstance(out, dict) and 'reply' in out and 'state' in out
    bad = run({'text': '', 'data': {'checkout_id': 'co-none', 'receipt': {}}}, kit)
    assert isinstance(bad, dict) and bad.get('state') == 'rejected'
    return True
