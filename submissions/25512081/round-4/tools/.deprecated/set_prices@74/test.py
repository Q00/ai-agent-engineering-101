def test(run, kit):
    r = run({'override': {'G_TEST': 1234}, 'median': {'G_TEST': 1300}, 'dry': True}, kit)
    assert r['ok'] and r['prices']['override']['G_TEST'] == 1234
    assert r['prices']['median']['G_TEST'] == 1300
    r2 = run({'override': {'G_TEST': None}, 'dry': True}, kit)
    assert 'G_TEST' not in r2['prices']['override']
    return True
