def test(run,kit):
 x=run({},kit)
 assert x.get('test') is True
