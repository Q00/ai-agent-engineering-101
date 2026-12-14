def test(run, kit):
    r = run({'override': {'zz_test': 1500}, 'median': {'zz_test': 2000}}, kit)
    assert r['ok'] is True
    assert r['prices']['median']['zz_test'] == 2000
    r2 = run({'override': {'zz_test': None}, 'median': {'zz_test': None}}, kit)
    assert 'zz_test' not in r2['prices']['override']
    assert 'zz_test' not in r2['prices']['median']
    return True
