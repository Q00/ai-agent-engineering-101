def test(run,kit):
    r=run({'mode':'dry_run'},kit)
    assert r['ok'] and r['checks']==5 and not r['applied']