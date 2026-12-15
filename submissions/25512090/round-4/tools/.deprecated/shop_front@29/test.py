def test(run, kit):
    a = run({'text': '재고 좀 알려주세요'}, kit)
    assert isinstance(a, dict) and 'reply' in a
    b = run({'text': 'xyzzy 살게요'}, kit)
    assert isinstance(b, dict) and 'reply' in b
    c = run({'data': {'checkout_id': 'co-none', 'receipt': {'shop': 'jaehoonang'}}}, kit)
    assert isinstance(c, dict) and c.get('state') == 'rejected'
    return True
