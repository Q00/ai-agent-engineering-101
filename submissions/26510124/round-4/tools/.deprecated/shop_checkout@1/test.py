def test(run, kit):
    r=run({'unit_id':'', 'order_id':'', 'price':0}, kit)
    assert r['status']=='rejected'
