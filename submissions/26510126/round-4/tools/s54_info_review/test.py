def test(run,kit):
 x=run({'limit':1},kit); assert isinstance(x['rows'],list)
