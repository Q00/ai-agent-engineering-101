def test(run,kit):
 x=run({'op':'inventory'},kit); assert x['status']==200
 y=run({'op':'search','terms':['계란'],'limit':3},kit); assert y['status']==200 and isinstance(y['body'],list)
 z=run({'op':'inventory_search','terms':['비타민']},kit); assert z['status']==200 and isinstance(z['body'],list)
