def test(run,kit):
    a=run({'mode':'dry_run'},kit)
    assert a['ok'] and a['checks']==13 and not a['applied'],a
    b=run({'mode':'apply'},kit)
    assert b==a,b