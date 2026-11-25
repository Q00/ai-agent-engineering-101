def test(run, kit):
    g = lambda u, st, sc, cap: run({'_gate': {'units': u, 'shelf_target': st, 'scost': sc, 'cap': cap, 'ceil': 1500000}}, kit)['gate']
    assert g(82, 298, 500000, 450000) == 'go'
    assert g(82, 298, 1600000, 450000) == 'ceiling'
    assert g(300, 298, 500000, 450000) == 'target'
    assert g(300, 298, 300000, 450000) == 'go'
    r = run({}, kit)
    assert r.get('test') is True
