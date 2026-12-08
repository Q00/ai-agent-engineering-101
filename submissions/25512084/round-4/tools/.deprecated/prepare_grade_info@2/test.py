def test(run,kit):
    r=run({},kit)
    assert r['ok'] and r['cases']==3 and not r['deployed']
    return r