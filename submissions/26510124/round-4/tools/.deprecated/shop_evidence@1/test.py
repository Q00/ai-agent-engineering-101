def test(run, kit):
    r = run({'raw_chars': 100}, kit)
    assert isinstance(r, dict) and r.get('ok') is True
    assert 'normalized' in r
