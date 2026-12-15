def test(run, kit):
    # sandbox: no network expected; just verify shape and no crash
    r = run({'keywords': ['zzz-does-not-exist'], 'urls': ['https://market.ourolabs.ai/ROUND4.md'], 'width': 10}, kit)
    assert 'sources' in r and 'errors' in r
    return {'ok': True}
