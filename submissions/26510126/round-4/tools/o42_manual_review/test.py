def test(run,kit):
 r=run({'index':0,'decision':'no-checkout','reason':'시험','missing':True},kit); assert r['row']['reason']=='시험' and 0 not in r['missing']
