def test(run, kit):
    r = run({'path': '/api/inventory'}, kit)
    assert 'status' in r
