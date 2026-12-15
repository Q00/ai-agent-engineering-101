def test(run, kit):
    r = run({}, kit)
    assert r['round'] == 4
    assert r['at'] > 0
    assert 'directory' in r or len(r['errors']) > 0
    return True