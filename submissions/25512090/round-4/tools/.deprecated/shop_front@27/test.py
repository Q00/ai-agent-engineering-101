def test(run, kit):
    r = run({'text': '재고 좀 알려주세요'}, kit)
    assert isinstance(r, dict) and 'reply' in r and 'state' in r
    r2 = run({'text': '살게요'}, kit)
    assert isinstance(r2, dict) and 'reply' in r2
    r3 = run({'text': '살게요', 'data': {'checkout_id': 'co-none', 'receipt': {'shop': 'x'}}}, kit)
    assert isinstance(r3, dict) and r3.get('state') != 'completed'
    return True
