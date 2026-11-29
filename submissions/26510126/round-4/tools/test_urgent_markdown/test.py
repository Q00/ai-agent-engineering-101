def test(run, kit):
    assert run({}, kit) == {'ok': False, 'reason': 'isolated test'}
