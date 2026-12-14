def test(run, kit):
    r = run({'override': {'x1': 1234}, 'median': {'x1': 1300}}, kit)
    assert r['override']['x1'] == 1234
    assert r['median']['x1'] == 1300
    r2 = run({'median': {'x1': None}}, kit)
    assert isinstance(r2.get('median'), dict)
    assert 'x1' not in r2['median']
    return True
