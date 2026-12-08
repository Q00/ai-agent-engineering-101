def test(run, kit):
    assert 'error' in run({'hash':'bad'},kit)
    return True
