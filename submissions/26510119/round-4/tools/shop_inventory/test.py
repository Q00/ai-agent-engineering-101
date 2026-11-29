def test(run,kit):
 r=run({'summary':True},kit)
 assert 'status' in r
 return True
