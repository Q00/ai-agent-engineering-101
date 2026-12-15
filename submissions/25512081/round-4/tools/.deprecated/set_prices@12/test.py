def test(run, kit):
    r = run({'median': {'__t': 1234}}, kit)
    assert isinstance(r, dict) and r.get('median', {}).get('__t') == 1234
    r = run({'median': {'__t': None}}, kit)
    assert '__t' not in r.get('median', {})
    return True
