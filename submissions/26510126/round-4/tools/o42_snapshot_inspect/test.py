def test(run,kit):
 x=run({},kit);assert isinstance(x['count'],int) and isinstance(x['keys'],list)
