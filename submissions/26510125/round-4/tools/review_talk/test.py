def test(run,kit):
 r=run({},kit)
 assert 'recent' in r and isinstance(r['recent'],list) and len(r['recent'])<=40
