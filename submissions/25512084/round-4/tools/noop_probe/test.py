def test(run,kit):
    assert run({'x':1},kit)['echo']=={'x':1}
