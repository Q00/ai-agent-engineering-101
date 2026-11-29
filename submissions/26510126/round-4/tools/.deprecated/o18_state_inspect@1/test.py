def test(run,kit):
 r=run({},kit)
 assert 'test_o18_labels.json' in r and 'checkout_locks.json' in r
