def test(run, kit):
    assert run({'text':''},kit)['error']=='invalid text'
