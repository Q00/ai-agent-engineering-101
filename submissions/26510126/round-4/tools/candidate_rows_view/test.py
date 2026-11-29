def test(run,kit):
 r=run({'limit':1},kit); assert 'rows' in r and 'total' in r
