def test(run, kit):
    r = run({'text': ''}, kit)
    assert isinstance(r, dict) and 'reply' in r and 'state' in r
    r2 = run({'text': '주세요', 'data': {'checkout_id': 'co-none-0000', 'receipt': {'shop': 'x', 'tx_hash': '0x0'}}}, kit)
    assert r2['state'] == 'rejected'
    r3 = run({'text': '', 'data': {'checkout_id': 'co-none-0000'}}, kit)
    assert r3['state'] == 'rejected'
    return True
