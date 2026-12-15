def test(run,kit):
    r=run({'mode':'dry_run','path':'zzz_none.py'},kit)
    assert r.get('ok') is False
    r2=run({'mode':'dry_run'},kit)
    assert isinstance(r2,dict) and 'ok' in r2
