def test(run,kit):
 x=run({},kit)
 assert isinstance(x,str) and len(x)<=1500