def test(run, kit):
    r=run({'customer':'x','order_id':'none','sender':'0x1','amount':1},kit)
    assert r['ok'] is False
