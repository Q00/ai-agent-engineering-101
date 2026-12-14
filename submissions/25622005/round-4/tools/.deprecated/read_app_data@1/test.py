def test(run, kit):
    result = run({}, kit)
    assert isinstance(result, dict)
    assert 'directives.json' in result and 'market_apis.json' in result
