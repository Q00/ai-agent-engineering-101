def test(run,kit):
 assert isinstance(run({},kit),list)
 assert isinstance(run({'indices':[90,104]},kit),list)
