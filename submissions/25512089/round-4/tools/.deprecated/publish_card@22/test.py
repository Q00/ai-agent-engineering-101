def test(run,kit):
 r=run({},kit); assert r['ok']; ids=[x['id'] for x in r['card']['skills']]; assert len(ids)==len(set(ids))