def test(run,kit):
    r=run({},kit)
    assert r['ok'] and r['checks']==8 and not r['applied']