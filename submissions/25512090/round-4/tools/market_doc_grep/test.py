def test(run, kit):
    r = run({'pattern': 'ledger'}, kit)
    assert isinstance(r, dict)
    assert 'hits' in r
    return True
