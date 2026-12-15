def test(run, kit):
    r = run({'texts': ['쌀 있나요?'], 'path': '../x.py'}, kit)
    assert r.get('error') == 'bad path'
    r = run({'texts': ['쌀 있나요?']}, kit)
    assert 'rows' in r and len(r['rows']) == 1
