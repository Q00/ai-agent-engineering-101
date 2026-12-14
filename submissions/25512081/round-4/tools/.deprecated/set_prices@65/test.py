def test(run, kit):
    r = run({'median': {'G08f8a849': 12300}, 'dry': True}, kit)
    assert r['ok'] and r['dry']
    assert r['prices']['median']['G08f8a849'] == 12300
    r2 = run({'override': {'Ge7c7a1f6': 1}, 'dry': True}, kit)
    assert r2['prices']['override']['Ge7c7a1f6'] == 1
