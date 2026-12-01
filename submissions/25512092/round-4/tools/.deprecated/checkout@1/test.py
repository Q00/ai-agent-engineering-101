def test(run,kit):
 r=run({'sku':'__absent__','price':1000,'session':'s'},kit)
 assert isinstance(r,dict)
 assert (not r.get('ok')) or ('checkout_jwt' in (r.get('data') or {}))
