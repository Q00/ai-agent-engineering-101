def test(run,kit):
    r=run({'mode':'dry_run'},kit)
    assert r['ok'] and not r['applied'] and r['isolated_checks']==4
