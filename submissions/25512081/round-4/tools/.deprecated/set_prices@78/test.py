def test(run, kit):
    r = run({'median': {'X': 100}, 'dry': True}, kit)
    assert r['ok'] and r['dry']
    assert r['prices']['median']['X'] == 100
    r2 = run({'override': {'Y': 5}, 'dry': True}, kit)
    assert r2['prices']['override']['Y'] == 5
    return True
