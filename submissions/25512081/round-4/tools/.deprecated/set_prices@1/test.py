def test(run, kit):
    r = run({'override': {'G0011e806': 10500}}, kit)
    assert r['ok'] and r['prices']['override']['G0011e806'] == 10500
    r = run({'override': {'G0011e806': None}}, kit)
    assert 'G0011e806' not in r['prices']['override']
