def test(run, kit):
    r=run({'sku':'T','name':'x','unit':'u','grade':'A','price':1,'quantity':1,'purchase_method':'m'},kit)
    assert r['ok']
    assert any(x.get('sku')=='T' for x in r['products'])
    r=run({'sku':'T','name':'x','unit':'u','grade':'B','price':2,'quantity':2,'purchase_method':'m'},kit)
    assert len([x for x in r['products'] if x.get('sku')=='T'])==1
