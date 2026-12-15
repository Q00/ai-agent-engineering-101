def test(run,kit):
    r=run({'dry_run':True},kit)
    assert isinstance(r,dict) and 'balance' in r and 'alert_due' in r and r['dry_run'] is True
    assert r.get('balance') is None or isinstance(r.get('balance'),int)
    assert 'sleep_seconds' in r
