def test(run, kit):
    r=run({},kit)
    assert isinstance(r,dict)
    assert 'restock_status' in r
    assert 'quotes' in r
    assert isinstance(r['quotes'],list)
