def test(run, kit):
    result = run({}, kit)
    assert 'inventory' in result
    assert 'catalog' in result
