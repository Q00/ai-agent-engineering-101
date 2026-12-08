def test(run,kit):
    r=run({'mode':'dry_run'},kit)
    assert r['ok'] and not r['applied'] and len(r['checks'])==4
