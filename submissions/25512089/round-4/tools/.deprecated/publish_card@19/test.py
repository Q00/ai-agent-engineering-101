def test(run,kit):
 r=run({},kit); assert r['ok'] and r['card']['roles']==['shop']
 assert '생수' in r['card']['description']
