def test(run, kit):
    result = run({}, kit)
    assert isinstance(result, dict)
    assert 'cards' in result or 'error' in result
