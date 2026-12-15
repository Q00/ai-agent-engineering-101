def test(run, kit):
    result = run({'buyer': '테스트손님', 'amount': 100}, kit)
    assert result['approved'] == [{'id': 'r1', 'credits': 100, 'order': {'id': 'o1', 'product_name': '테스트 상품', 'grade': 'B'}}]
    assert result['orders'] == [{'sku': 'sample', 'grade': 'B', 'refund_credits': 100}]
    assert run({'buyer': '테스트손님', 'amount': 101}, kit) == {'approved': [], 'orders': []}
