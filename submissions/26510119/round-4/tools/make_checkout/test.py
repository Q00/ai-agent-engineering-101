def test(run,kit):
    r=run({'sku':'nonexistent','unit':'nonexistent','price':1,'claim':'C'},kit)
    assert r['ok'] is False
