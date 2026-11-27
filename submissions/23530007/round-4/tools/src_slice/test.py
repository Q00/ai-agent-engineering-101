def test(run, kit):
    r = run({'name': 'restock', 'start': 0, 'n': 5}, kit)
    assert 'text' in r, r
    r = run({'path': '../x.py'}, kit)
    assert 'error' in r
