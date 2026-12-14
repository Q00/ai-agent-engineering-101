def test(run, kit):
    r = run({'override': {'X1': 100}, 'median': {'X1': 120}}, kit)
    assert r['override']['X1'] == 100
    assert r['median']['X1'] == 120
    r2 = run({'median': {'X1': None}}, kit)
    assert 'X1' not in r2.get('median', {})
    assert r2['override']['X1'] == 100
    return True
