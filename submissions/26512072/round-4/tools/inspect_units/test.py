def test(run,kit):
 x=run({'skus':[]},kit)
 assert isinstance(x['units'],list)
