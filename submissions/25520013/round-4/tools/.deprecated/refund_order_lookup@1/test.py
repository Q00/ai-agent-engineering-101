def test(run, kit):
    result = run({'buyer': '테스트손님', 'amount': 100}, kit)
    assert result == {'orders': [{'sku': 'sample', 'grade': 'B', 'refund_credits': 100}]}
