def test(run,kit):
 r=run({},kit);assert r['config'][0]=='checkout_jwt' and r['length']<2800
