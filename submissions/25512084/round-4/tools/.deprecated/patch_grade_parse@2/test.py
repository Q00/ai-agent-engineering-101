def test(run,kit):
    r=run({'mode':'dry_run'},kit)
    assert isinstance(r,dict),r
    assert 'found' in r and 'compile_error' in r,r
    assert r['ok'] in (True,False)
