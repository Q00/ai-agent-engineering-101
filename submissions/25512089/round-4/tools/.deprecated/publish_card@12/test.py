def test(run,kit):
 r=run({},kit)
 assert r['ok']
 assert 'description' in r['card']
 assert r['card']['roles']==['shop']
