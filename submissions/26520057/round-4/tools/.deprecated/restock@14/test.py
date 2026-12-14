def test(run, kit):
    r = run({'budget': 0}, kit)
    assert isinstance(r, dict) and 'open' in r
    if r['open'] is True:
        assert r['spent'] == 0 and r['log'] == []
    elif 'sleep' in r:
        assert r['sleep'] >= 5
