def test(run, kit):
    result = run({}, kit)
    assert isinstance(result, dict)
    assert result
    assert any(name.endswith('.json') or name.endswith('.md') for name in result)
