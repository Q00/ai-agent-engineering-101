def test(run, kit):
    r = run({'text': '뭐 있어요?'}, kit)
    assert isinstance(r, dict) and 'reply' in r
    r2 = run({'text': 'xyz없는물건 주세요', 'data': {'checkout_id': 'co-nope', 'receipt': {'shop': 'jaehoonang', 'amount': 1, 'unit': 'u', 'sku': 's', 'tx_hash': '0x' + '0' * 64}}}, kit)
    assert r2.get('state') == 'rejected'
    return True
