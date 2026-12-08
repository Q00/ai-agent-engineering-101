def test(run,kit):
    r=run({},kit)
    assert r['test'] and r['method']=='SendMessage'
