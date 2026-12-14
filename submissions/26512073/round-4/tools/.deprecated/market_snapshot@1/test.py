def test(run,kit):
    assert 'error' in run({'kind':'bad'},kit)