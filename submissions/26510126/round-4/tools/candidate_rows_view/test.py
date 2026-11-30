def test(run,kit):
 r=run({'limit':1},kit)
 assert len(r['rows'])==min(1,r['total'])
