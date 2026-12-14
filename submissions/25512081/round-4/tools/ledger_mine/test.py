def test(run, kit):
    r = run({'limit': 3, 'kind': 'settle'}, kit)
    assert isinstance(r, dict)
    assert 'last_seq' in r or 'error' in r
    if 'my_urls' in r:
        assert isinstance(r['my_urls'], list)
        assert 'buyers_counted' in r
