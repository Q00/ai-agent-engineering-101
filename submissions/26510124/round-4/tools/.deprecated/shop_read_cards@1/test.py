def test(run, kit):
    r = run({'doc_chars': 200}, kit)
    assert isinstance(r, dict) and 'ok' in r
