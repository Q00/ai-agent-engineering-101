def test(run,kit):
 r=run({'limit':1},kit); assert 'units' in r and 'frozen_at' in r
