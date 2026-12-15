def test(run, kit):
    r = run({'texts': ['쌀 있나요?'], 'layers': ['a2a_new'], 'n': 40}, kit)
    assert 'rows' in r and len(r['rows']) == 1
