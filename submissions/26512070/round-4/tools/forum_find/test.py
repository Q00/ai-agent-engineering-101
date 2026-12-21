def test(run,kit):
 r=run({},kit)
 assert r['posts']==[]
 r=run({'threads':['-999999999'],'role':'buyer'},kit)
 assert r['posts']==[]
