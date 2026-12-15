def test(run, kit):
    assert run({'apply':False}, kit)['ok']
