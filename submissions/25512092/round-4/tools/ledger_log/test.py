def test(run, kit):
    r = run({'kind': 'inquiry', 'customer': 'test', 'message': '쌀 있어요?', 'sku': 'Gca37a3a4', 'asked_price': 10000, 'final_price': None, 'sold': False, 'result': 'out_of_stock'}, kit)
    assert r.get('ok') is True
    assert isinstance(r.get('count'), int) and r['count'] >= 1
    r2 = run({'kind': 'deal', 'customer': 'test', 'sku': 'G1e6600a6', 'asked_price': 14900, 'final_price': 14900, 'sold': True, 'result': 'settled'}, kit)
    assert r2['count'] == r['count'] + 1
    return True
