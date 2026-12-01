def test(run,kit):
 r=run({'limit':2},kit); assert 'items' in r and 'last_seq' in r
