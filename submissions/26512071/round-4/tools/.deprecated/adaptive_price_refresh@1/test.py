def test(run,kit):
    r=run({},kit); assert r['state']=='rejected' and r['reason']=='testing'