def test(run, kit):
    r = run({'test_prices': [{'sku': 'Gtest', '품목': '할인요거트', '등급': 'C', '가격': 425, '원가': 5000}]}, kit)
    assert r.get('ok') is True and len(r['products']) == 1 and r['products'][0]['price'] == 425, r
    r2 = run({'test_prices': [{'sku': 'Gtest', '품목': '초저가', '등급': 'C', '가격': 424, '원가': 5000}]}, kit)
    assert 'error' in r2, r2
