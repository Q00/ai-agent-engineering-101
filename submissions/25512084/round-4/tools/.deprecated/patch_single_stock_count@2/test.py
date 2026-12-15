def test(run,kit):
    r=run({'mode':'dry_run'},kit)
    assert r['ok'] and r['checks']==7 and not r['applied']