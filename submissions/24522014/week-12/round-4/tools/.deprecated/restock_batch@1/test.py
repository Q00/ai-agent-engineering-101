def test(run, kit):
    import json
    assert kit.testing is True
    # The real run needs a live market; in testing we only check that run exists and is callable
    # and that the function returns a dict shape when the restock is closed (no pay call).
    assert callable(run)
    res = run({}, kit)
    assert isinstance(res, dict)
    assert 'bought' in res and 'skipped' in res and 'total' in res
    return {'ok': True, 'keys': sorted(res.keys())}
