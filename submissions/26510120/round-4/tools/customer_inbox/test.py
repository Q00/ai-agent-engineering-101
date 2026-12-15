def test(run, kit):
    assert run({'text':'문의'}, kit) == {'defer': True}
