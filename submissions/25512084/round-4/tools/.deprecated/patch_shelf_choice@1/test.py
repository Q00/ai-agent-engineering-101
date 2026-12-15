def test(run, kit):
    r = run({'mode': 'selftest'}, kit)
    assert r['ok'] is True, r
    assert r['missing'] == [], r
    assert r['has_max'] and r['has_longq'], r
    bad = run({'mode': 'dry_run', 'path': '../x.py'}, kit)
    assert bad['ok'] is False, bad
