def test(run,kit):
    r=run({},kit)
    assert r['test'] and r['stored'] and r['sku']=='Ge7c7a1f6'
