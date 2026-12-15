def test(run, kit):
    assert run({}, kit).get('ok')
    return True