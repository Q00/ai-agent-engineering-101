def test(run, kit):
    x=run({},kit)
    assert isinstance(x,dict)
    assert isinstance(x['actions_60m'],dict)
    assert isinstance(x['actions_120m'],dict)
    assert set(x['posts']) == {'successful','blocked','unknown'}
    assert set(x['checkout']) == {'issued','delivered','settled'}
    assert x['sales_delta'] == 'unknown'
