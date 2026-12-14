def test(run,kit):
 r=run({'selftest':True},kit)
 assert r['ok'] is None
 assert r['a'] and r['a'].startswith('a')
 assert r['b'] and r['b'].startswith('b')
 assert r['c'] and r['c'].startswith('c')
 assert r['d'] and r['d'].startswith('d')
