def test(run, kit):
    r = run({}, kit)
    assert 'error' in r or r.get('compiles')
