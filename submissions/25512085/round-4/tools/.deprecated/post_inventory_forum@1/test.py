def test(run, kit):
    result = run({'max_items': 2}, kit)
    assert isinstance(result, dict)
    assert 'ok' in result
