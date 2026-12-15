def test(run, kit):
    r = run({'url': '/api/forum'}, kit)
    assert 'url' in r or 'status' in r
