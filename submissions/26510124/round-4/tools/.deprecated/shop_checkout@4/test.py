def test(run, kit):
    r = run({'unit_id':'u','order_id':'o','sku':'s','price':1,'claim':'B','warranty_hours':0}, kit)
    assert r['status'] == 'rejected'
    assert 'recovery' in r['reason']
