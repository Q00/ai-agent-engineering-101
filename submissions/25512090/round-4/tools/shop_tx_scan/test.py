def test(run, kit):
    out = run({'blocks': 3}, kit)
    assert isinstance(out, dict)
    assert 'txs' in out and 'head' in out
    return True
