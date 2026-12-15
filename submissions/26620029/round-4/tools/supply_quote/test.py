def test(run,kit):
    r=run({'sku':'invalid','qty':1},kit)
    assert 'status' in r
    return 'ok'
