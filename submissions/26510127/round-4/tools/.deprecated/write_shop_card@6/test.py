def test(run, kit):
    result=run({}, kit)
    assert result['ok'] is True
    assert result['skus'] >= 0
    assert result['units'] >= 0
