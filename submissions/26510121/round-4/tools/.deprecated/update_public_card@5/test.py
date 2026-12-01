def test(run,kit):
 r=run({},kit)
 assert 'G3314c8d9' in r['description']
 assert '수량' in r['description']
