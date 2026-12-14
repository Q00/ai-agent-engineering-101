def test(run, kit):
    r = run({'override': {'abc': 1234}, 'median': {'abc': 1500}}, kit)
    assert r['override']['abc'] == 1234
    assert r['median']['abc'] == 1500
    r2 = run({'median': {'abc': None}}, kit)
    assert 'abc' not in r2.get('median', {})
    return True
