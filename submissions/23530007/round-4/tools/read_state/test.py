def test(run, kit):
    r = run({'path': '../x'}, kit)
    assert 'error' in r