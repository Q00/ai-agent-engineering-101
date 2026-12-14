def test(run, kit):
    r = run({'override': {'abc': 1000}, 'median': {'abc': 1200}, 'dry': True}, kit)
    assert r['ok'] is True and r['dry'] is True
    assert r['prices']['median']['abc'] == 1200
    assert r['prices']['override']['abc'] == 1000
    r2 = run({'median': {'abc': None}, 'dry': True}, kit)
    assert 'abc' not in r2['prices']['median']
    return True
