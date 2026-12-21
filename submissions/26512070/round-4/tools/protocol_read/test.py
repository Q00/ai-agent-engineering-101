def test(run,kit):
 x=run({'terms':['inventory']},kit)
 assert isinstance(x,dict) and 'inventory' in x
