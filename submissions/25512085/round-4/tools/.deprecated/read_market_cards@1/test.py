def test(run, kit):
    assert kit.testing
    result = run({}, kit)
    assert isinstance(result, dict)
    assert 'directory' in result or 'error' in result
