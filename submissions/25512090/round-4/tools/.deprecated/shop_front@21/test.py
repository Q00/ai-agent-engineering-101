def test(run, kit):
    r = run({'text': '안녕하세요'}, kit)
    assert isinstance(r, dict) and 'reply' in r
    assert r.get('state') in ('completed', 'input_required', 'rejected')
    r2 = run({'text': 'x', 'data': {'checkout_id': 'co-none-0', 'receipt': {'tx_hash': '0x1'}}}, kit)
    assert r2.get('state') == 'rejected'
    return True
