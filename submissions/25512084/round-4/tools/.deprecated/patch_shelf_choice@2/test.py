def test(run, kit):
    r = run({'mode': 'selftest'}, kit)
    assert r['ok'] is True, r
    assert r['missing'] == [], r
    assert r['hit0'] and r['hit1'] and not r['hit2'], r
    bad = run({'mode': 'dry_run', 'path': '../x.py'}, kit)
    assert bad['ok'] is False, bad
