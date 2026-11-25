def test(run, kit):
    result=run({'paths':[]},kit)
    assert result == {}
