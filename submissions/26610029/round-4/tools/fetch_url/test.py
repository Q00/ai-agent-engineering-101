def test(run, kit):
    r = run({'url': 'https://example.com/x'}, kit)
    assert 'error' in r
