def test(run,kit):
 r=run({},kit)
 assert 'error' in r or (r['ok'] and isinstance(r['products'],list))
