def test(run, kit):
    result=run({'paths':['/api/village']},kit)
    assert isinstance(result,list)
    assert len(result)==1
