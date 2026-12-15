def test(run, kit):
    assert run({}, kit) == {'testing': True}
