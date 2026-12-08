def test(run, kit):
    r = run({'urls': []}, kit)
    assert isinstance(r, dict) and r.get('count') == 0
