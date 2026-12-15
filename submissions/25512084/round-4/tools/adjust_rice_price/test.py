def test(run,kit):
 r=run({'price':8400},kit)
 assert r['ok'] and r['price']==8400
 assert not run({'price':1},kit)['ok']
