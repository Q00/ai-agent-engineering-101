def test(run, kit):
    r = run({'text': '재고 좀 알려주세요'}, kit)
    assert isinstance(r, dict) and 'reply' in r
    assert r.get('state') in ('input_required', 'completed', 'rejected')
    r2 = run({'text': 'x', 'data': {'checkout_id': 'co-nonexistent', 'receipt': {'shop': 'jaehoonang', 'unit': 'u', 'sku': 's', 'amount': 1, 'tx_hash': ''}}}, kit)
    assert r2.get('state') == 'rejected'
    r3 = run({'text': 'x', 'data': {'checkout_id': 'co-nonexistent'}}, kit)
    assert r3.get('state') == 'input_required'
    return True
