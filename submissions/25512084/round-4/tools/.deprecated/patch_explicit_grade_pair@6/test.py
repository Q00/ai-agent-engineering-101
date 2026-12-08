def test(run,kit):
    a=run({'mode':'dry_run'},kit)
    assert a['ok'] and not a['applied'] and a['isolated_checks']==5,a
