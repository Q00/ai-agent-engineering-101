def test(run, kit):
    r=run({'mode':'selftest'},kit)
    assert r.get('ok') is True, r
    assert len(r.get('hits') or [])>=2, r
    r2=run({'mode':'dry_run'},kit)
    assert isinstance(r2,dict), r2
    return True
