def test(run, kit):
    assert run({'ids':[]},kit)=={}
    assert 'error' in run({'ids':['unknown']},kit)