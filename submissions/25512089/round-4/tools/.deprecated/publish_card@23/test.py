def test(run,kit):
 r=run({},kit); assert r['ok']
 assert '4042' in r['card']['description']
 ids=[x['id'] for x in r['card']['skills']]; assert len(ids)==len(set(ids))
