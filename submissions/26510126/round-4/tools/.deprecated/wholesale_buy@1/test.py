def test(run, kit):
    x=run({}, kit)
    assert 'card' in x
    assert isinstance(x['card'], dict)
