def test(run, kit):
    x=run({'method':'GET','path':'/api/market-key'},kit)
    assert x['status']==200
