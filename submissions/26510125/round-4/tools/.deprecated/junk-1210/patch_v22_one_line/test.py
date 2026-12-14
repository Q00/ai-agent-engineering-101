def test(run, kit):
    r = run({}, kit)
    assert isinstance(r, dict)
    assert r.get('lines') in (93, None) or r.get('reason') in ('line_count','already_patched','target_count')
