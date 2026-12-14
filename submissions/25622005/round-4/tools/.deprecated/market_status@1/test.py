def test(run,kit):
 x=run({},kit); assert isinstance(x,str); assert len(x)<=1500