def test(run, kit):
    r = run({'override': {'G08f8a849': 11070}, 'median': {'G08f8a849': 12300}, 'dry': True}, kit)
    assert r['ok'] and r['dry']
    assert r['prices']['median']['G08f8a849'] == 12300
    assert r['prices']['override']['G08f8a849'] == 11070
    r2 = run({'override': {'X1': None}, 'dry': True}, kit)
    assert r2['ok']
    return True
