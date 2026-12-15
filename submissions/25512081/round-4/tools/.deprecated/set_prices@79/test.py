def test(run, kit):
    r = run({'override': {'G_TEST': 1234}, 'median': {'G_TEST': 2000}, 'dry': True}, kit)
    assert r['ok'] and r['dry']
    assert r['prices']['override']['G_TEST'] == 1234
    assert r['prices']['median']['G_TEST'] == 2000
    r2 = run({'override': {'G_TEST': None}, 'dry': True}, kit)
    assert 'G_TEST' not in r2['prices']['override']
    return True
