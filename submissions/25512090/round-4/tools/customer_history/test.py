def test(run, kit):
    import os
    if os.path.exists('customer_history.json'):
        os.remove('customer_history.json')
    a = run({'action': 'record', 'buyer': '이종길-4874', 'order': 'o-d1d9253489fe', 'sku': 'G36ca7485', 'name': '제철과일 사과 가정용 2kg', 'amount': 8500, 'unit': 'u-eb0b8ecc16cb', 'tx_hash': '0x41e2fe60f24b2aac2dd616eadcd1c005189c1dd46876b66ab4a8548ad9eb603e', 'seq': 109257}, kit)
    assert len(a['history']) == 1, a
    b = run({'action': 'record', 'buyer': '이종길-4874', 'order': 'o-d1d9253489fe', 'sku': 'G36ca7485', 'amount': 8500, 'unit': 'u-eb0b8ecc16cb', 'tx_hash': '0x41e2fe60f24b2aac2dd616eadcd1c005189c1dd46876b66ab4a8548ad9eb603e', 'seq': 109257}, kit)
    assert b.get('duplicate') is True, b
    c = run({'action': 'record', 'buyer': '무명', 'amount': 1}, kit)
    assert 'error' in c, c
    g = run({'action': 'get', 'buyer': '이종길-4874'}, kit)
    assert len(g['history']) == 1, g
