def test(run,kit):
    import shutil
    r=run({'mode':'dry_run'},kit)
    assert isinstance(r,dict) and 'files' in r,r
    assert r['ok'] in (True,False)
