def test(run,kit):
    out=run({'mode':'dry_run'},kit)
    assert out['ok'] and out['isolated_checks']==4 and not out['applied']