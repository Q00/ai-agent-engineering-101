def test(run, kit):
    r = run({'override': {'G1': 100}, 'median': {'G1': 120}, 'dry': True}, kit)
    assert r.get('ok') is True
    assert r['prices']['median']['G1'] == 120
    assert r['prices']['override']['G1'] == 100
    r2 = run({'median': {'G1': None}, 'dry': True}, kit)
    assert 'G1' not in r2['prices']['median']
    return True
