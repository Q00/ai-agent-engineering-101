def test(run, kit):
    r = run({'text': '재고 알려주세요'}, kit)
    assert isinstance(r, dict) and 'reply' in r and 'state' in r
    r2 = run({'text': 'x', 'data': {'checkout_id': 'co-none', 'receipt': {'tx_hash': '0x1'}}}, kit)
    assert isinstance(r2, dict) and 'reply' in r2
    assert r2.get('state') != 'completed' or 'co-none' not in str(r2.get('data'))
    return True
