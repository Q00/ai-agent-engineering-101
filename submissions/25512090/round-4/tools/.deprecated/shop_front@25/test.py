def test(run, kit):
    out = run({'text': '재고 알려주세요'}, kit)
    assert isinstance(out, dict) and 'reply' in out
    bad = run({'text': '', 'data': {'checkout_id': 'co-none', 'receipt': {'shop': 'x'}}}, kit)
    assert isinstance(bad, dict) and bad.get('state') == 'rejected'
    empty = run({'text': ''}, kit)
    assert isinstance(empty, dict) and empty.get('state') == 'input_required'
    return True
