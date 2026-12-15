def test(run, kit):
    assert run({}, kit) == {'ok': True}
    assert run({'arbitrary': 'value'}, kit) == {'ok': True}
