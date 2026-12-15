def test(run, kit):
    assert run({'unexpected': 1}, kit)['error'] == 'unexpected arguments'
