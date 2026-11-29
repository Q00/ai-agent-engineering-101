def test(run,kit):
 r=run({'limit':2},kit);assert r['count']>=len(r['rows'])
