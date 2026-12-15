def test(run,kit):
 base=[{'sku':'G1','unit':'u1','grade':'A'},{'sku':'G2','unit':'u2','grade':'B'}]
 a={'sku':'G3','name':'n','unit':'u3','grade':'C','price':9,'quantity':1,'purchase_method':'m'}
 r=run({**a,'_mock':{'card':{'products':base},'inventory':[{'sku':'G3','unit':'u3','grade':'C'}]}},kit)
 assert r['ok'] and any(x.get('unit')=='u1' for x in r['products']) and len(r['products'])==3
 dup=[base[0],{'sku':'old','unit':'u1','grade':'C'},base[1],{'sku':'T','unit':'t','grade':'A'}]
 b={'sku':'G1','name':'new','unit':'u1','grade':'A','price':7,'quantity':1,'purchase_method':'m'}
 r=run({**b,'_mock':{'card':{'products':dup},'inventory':[{'sku':'G1','unit':'u1','grade':'A'}]}},kit)
 assert r['ok'] and sum(x.get('unit')=='u1' for x in r['products'])==1 and len(r['products'])==2
 r=run({**b,'grade':'B','_mock':{'card':{'products':base},'inventory':[{'sku':'G1','unit':'u1','grade':'A'}]}},kit)
 assert not r['ok']
