def test(run, kit):
    assert run({}, kit).get('state') == 'rejected'
