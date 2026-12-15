def test(run,kit):
    r=run({'mode':'dry_run'},kit)
    assert r['ok'] and not r['applied']
    if 'tests' in r: assert all(r['tests'].values())
