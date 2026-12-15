def test(run, kit):
    assert run({}, kit) == {'verified': False, 'price': None, 'name': None}
