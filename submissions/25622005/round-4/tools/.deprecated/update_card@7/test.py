def test(run, kit):
    r = run({'test_prices': [{'sku': 'Gtest', '품목': '할인요거트', '등급': 'C', '가격': 425, '원가': 5000}]}, kit)
    assert r.get('ok') is True and len(r['products']) == 1 and r['products'][0]['price'] == 425 and r['description'].startswith('신뢰와 행복의 상점 다이소입니다. 뭐든 다 있어요. 합리적인 가격과 좋은 품질만 취급합니다.'), r
