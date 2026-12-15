def test(run, kit):
    r = run({}, kit)
    assert 'missing_patterns' in r and r['applied'] is False