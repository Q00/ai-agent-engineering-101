def test(run,kit):
 r=run({},kit); assert r['ok'] and r['card']['roles']==['shop']
 assert len({x['id'] for x in r['card']['skills']})==len(r['card']['skills'])
