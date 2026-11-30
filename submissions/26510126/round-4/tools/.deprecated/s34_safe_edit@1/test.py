def test(run,kit):
 r=run({},kit)
 assert r['path']=='test_s34_edit.py' and r['length']>0
