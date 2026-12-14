def test(run, kit):
    x=run({},kit)
    assert x['wallet']['role']=='shop' and int(x['wallet']['wei'])>=0
    assert int(x['wallet']['credit_wei'])>0 and '/api/inventory' in x
