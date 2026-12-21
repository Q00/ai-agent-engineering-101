def test(run,kit):
 r=run({},kit)
 assert 'wake' in r and isinstance(r['wake'],bool)
 if r.get('orders'): assert r['wake'] and all(x.get('item') and x.get('quantity') for x in r['orders'])
