def test(run,kit):
 r=run({'refresh':True},kit)
 assert isinstance(r,dict) and 'errors' in r
