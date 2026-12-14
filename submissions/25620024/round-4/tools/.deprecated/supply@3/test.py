def test(run,kit):
 r=run({'selftest':True},kit)
 assert r['ok'] is None
 assert r['a'] and r['a'].startswith('a')
 assert r['b'] and r['b'].startswith('b')
 assert r['c'] and r['c'].startswith('c')
 assert r['d'] and r['d'].startswith('d')
 assert run({'test_wait':3},kit)['wait']==3.5
 assert run({'test_wait':30},kit)['wait']==12
