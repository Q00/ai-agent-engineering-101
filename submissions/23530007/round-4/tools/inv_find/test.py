def test(run, kit):
    assert run({'q': ['생수']}, kit)['ok']
