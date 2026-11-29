def test(run,kit):
 r=run({'limit':1},kit)
 assert isinstance(r['rows'],list) and r['total']>=len(r['rows'])
