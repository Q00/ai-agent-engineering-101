def test(run, kit):
    import json
    result = run({'policy': {'allow_restock': True, 'cash_floor_credits': 1500000}}, kit)
    assert result.get('ok') is True
