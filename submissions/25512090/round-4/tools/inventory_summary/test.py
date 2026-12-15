def test(run, kit):
    out = run({}, kit)
    assert 'skus' in out
    assert 'total_units' in out
    return True
