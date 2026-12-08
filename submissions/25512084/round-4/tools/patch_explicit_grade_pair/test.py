def test(run,kit):
    o=run({'mode':'dry_run'},kit)
    assert o['ok'] and o['isolated_checks']==7 and not o['applied']
