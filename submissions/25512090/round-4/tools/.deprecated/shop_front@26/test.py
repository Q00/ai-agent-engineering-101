def test(run, kit):
    r = run({'text': '재고 알려주세요'}, kit)
    assert isinstance(r, dict) and 'reply' in r
    r2 = run({'text': 'x', 'data': {'checkout_id': 'co-none', 'receipt': {'tx_hash': ''}}}, kit)
    assert r2.get('state') == 'rejected'
    return True
