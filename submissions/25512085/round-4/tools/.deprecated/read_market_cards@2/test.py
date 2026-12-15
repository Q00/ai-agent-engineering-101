def test(run, kit):
    result = run({}, kit)
    assert isinstance(result, dict)
    assert 'directory' in result or 'error' in result
