def test(run, kit):
    r = run({'file': 'customers', 'n': 3}, kit)
    assert isinstance(r['rows'], list) and len(r['rows']) <= 3
    assert 'error' in run({'file': '../card'}, kit)
