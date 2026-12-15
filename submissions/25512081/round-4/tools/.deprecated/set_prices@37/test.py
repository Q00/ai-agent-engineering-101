def test(run, kit):
    r = run({'median': {'A': 100}, 'dry': True}, kit)
    assert r['ok'] is True
    assert r['prices']['median']['A'] == 100
    assert r['dry'] is True
    return True
