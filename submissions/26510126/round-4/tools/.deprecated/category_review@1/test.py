def test(run, kit):
    assert isinstance(run({'name':'__not_a_customer__'},kit),list)
