def test(run,kit):
 r=run({'lines':[304,305]},kit)
 assert isinstance(r['rows'],list)
