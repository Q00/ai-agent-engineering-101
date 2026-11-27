def test(run, kit):
    r = run({'file': '../x', 'q': ['a']}, kit)
    assert 'error' in r
    r = run({'file': 'state/offers.jsonl', 'q': ['zzz_none'], 'n': 3}, kit)
    assert isinstance(r, dict)
