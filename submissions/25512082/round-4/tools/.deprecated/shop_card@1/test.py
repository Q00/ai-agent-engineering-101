def test(run, kit):
 r=run({},kit); assert r['published'] and r['card']['skills'][0]['id']=='sales'
