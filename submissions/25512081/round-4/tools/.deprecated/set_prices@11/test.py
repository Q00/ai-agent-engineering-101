def test(run, kit):
    r = run({'override': {'a': 100}, 'median': {'a': 200}}, kit)
    assert r['override']['a'] == 100
    assert r['median']['a'] == 200
    r = run({'median': {'a': None, 'b': 300}}, kit)
    assert 'a' not in r['median']
    assert r['median']['b'] == 300
    assert r['override']['a'] == 100
    return True
