def test(run, kit):
    assert kit.testing
    out=run({},kit)
    assert 'checkout' in out['description']
    assert '{' not in out['description']
