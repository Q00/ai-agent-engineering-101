def test(run,kit):
    r=run({'mode':'dry_run'},kit)
    assert isinstance(r,dict) and 'ok' in r, r
    r2=run({'path':'../x.py'},kit)
    assert r2.get('ok') is False, r2
