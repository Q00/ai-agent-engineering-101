def test(run, kit):
    x=run({'keyword':'inquir'},kit)
    assert 'matches' in x
