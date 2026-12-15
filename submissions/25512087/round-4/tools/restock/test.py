def test(run,kit):
 r=run({'items':[]},kit)
 assert r.get('items')==[] and r.get('spent')==0
