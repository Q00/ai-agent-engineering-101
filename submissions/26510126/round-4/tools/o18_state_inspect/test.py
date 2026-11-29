def test(run,kit):
 assert 'checkout_locks.json' in run({},kit)
 assert isinstance(run({'labels':True},kit)['labels'],dict)
