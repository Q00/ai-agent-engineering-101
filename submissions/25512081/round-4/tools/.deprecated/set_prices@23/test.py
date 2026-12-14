def test(run, kit):
    r = run({'override': {'X1': 1000}, 'median': {'X1': 1200}}, kit)
    assert r['ok'] and r['prices']['median']['X1'] == 1200
    assert r['prices']['override']['X1'] == 1000
    r = run({'median': {'X1': None}}, kit)
    assert 'X1' not in r['prices']['median']
    assert r['prices']['override']['X1'] == 1000
    return True
