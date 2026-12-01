def test(run,kit):
 r=run({'index':0,'decision':'no-checkout','reason':'시험'},kit); assert r['row']['reason']=='시험'
