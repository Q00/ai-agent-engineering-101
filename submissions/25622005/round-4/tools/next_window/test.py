def test(run, kit):
    result=run({},kit)
    assert isinstance(result,dict)
    assert 'is_open' in result
    assert 'next_window_seconds' in result
