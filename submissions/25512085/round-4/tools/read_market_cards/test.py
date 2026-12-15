def test(run, kit):
    result = run({'entity':'forum'}, kit)
    assert isinstance(result, dict)
    assert 'skills' in result or 'error' in result
