def test(run,kit):
 r=run({'dry_run':True},kit)
 assert 'balance' in r and 'alert' in r and 'notify' in r and 'error' in r
 assert r['error'] is None or r['balance'] is None
