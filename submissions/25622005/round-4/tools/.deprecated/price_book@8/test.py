def test(run,kit):
 r=run({},kit)
 assert 'error' in r or (r['ok'] and r['count']==len(r['prices']))