def test(run, kit):
    assert run({'order_id': 'o-test'}, kit)['matches'] == [{'name': '테스트 상품', 'grade': 'B'}]
    assert run({'order_id': 'o-absent'}, kit)['matches'] == []
