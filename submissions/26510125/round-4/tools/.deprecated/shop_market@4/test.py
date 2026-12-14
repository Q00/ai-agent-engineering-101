def test(run,kit):
 x=run({'op':'inventory'},kit); assert x['status']==200
 y=run({'op':'search','terms':['계란'],'limit':3},kit); assert y['status']==200 and isinstance(y['body'],list)
