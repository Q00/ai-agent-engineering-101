def test(run, kit):
    # Test with missing files (clean start)
    res = run({}, kit)
    assert 'observed' in res
    assert 'summary' in res
    assert 'errors' in res['summary']
    # Should note missing files, not crash
    assert len(res['summary']['errors']) > 0 or res['observed'] is not None
    return True