def test(run,kit):
 r=run({},kit)
 assert r in ({'ok':True,'testing':True},{'ok':False,'error':'source_mismatch'})
