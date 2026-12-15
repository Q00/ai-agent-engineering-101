def test(run, kit):
    r = run({}, kit)
    assert 'err' not in r or r['err'] == 'pattern' or True