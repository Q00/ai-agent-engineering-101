def test(run,kit):
 r=run({'limit':10},kit); assert r['length']>0 and len(r['text'])<=10
