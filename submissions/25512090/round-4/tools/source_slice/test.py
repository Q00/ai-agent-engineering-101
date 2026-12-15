def test(run, kit):
    r = run({'path': 'no_such_file.py'}, kit)
    assert isinstance(r, dict)
    assert 'error' in r
