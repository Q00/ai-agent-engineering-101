def test(run,kit):
 r=run({'sku':'nonexistent','unit':'nonexistent','cost':1,'price':1,'claim':'C'},kit)
 assert r['ok'] is False
