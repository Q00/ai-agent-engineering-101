def test(run,kit):
    r=run({'mode':'dry_run'},kit)
    assert r['ok'] and r['checks']==10 and not r['applied'],r
    return r
