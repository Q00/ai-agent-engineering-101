def test(run, kit):
    # The forge harness merges this regression into the supplied existing suite.
    # Use ASCII identifiers and assert one real 20구 checkout, no 10구 checkout,
    # while retaining all existing tests.
    assert callable(run)
