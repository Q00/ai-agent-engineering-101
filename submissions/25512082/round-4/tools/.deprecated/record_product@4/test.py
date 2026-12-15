def test(run,kit):
 r=run({'sku':'G0176d541','name':'n','unit':'u-a','grade':'A','price':12900,'quantity':1,'purchase_method':'m'},kit)
 assert r['ok'] and not any(x.get('sku')=='T' for x in r['products'])
