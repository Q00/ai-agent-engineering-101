def test(run,kit):
    r=run({'mode':'dry_run'},kit)
    assert r['ok'] and not r['applied'] and r['isolated_cases']==7