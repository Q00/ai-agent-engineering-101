def test(run,kit):
 r=run({},kit)
 assert len(r['sha256'])==64
