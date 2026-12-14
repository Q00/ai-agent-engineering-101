def test(run, kit):
    r=run({},kit)
    assert r['status'] in ('patched','already_or_not_found','refused','missing')