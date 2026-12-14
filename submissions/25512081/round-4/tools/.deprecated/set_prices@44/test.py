def test(run, kit):
    r = run({'override': {'zz_test': 100}, 'median': {'zz_test': 120}, 'dry': True}, kit)
    assert r['ok'] and r['prices']['median']['zz_test'] == 120
    r2 = run({'median': {'zz_test': None}, 'dry': True}, kit)
    assert 'zz_test' not in r2['prices']['median']
