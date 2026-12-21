def test(run,kit):
    x=run({'paths':['/api/village']},kit)
    assert isinstance(x,list) and len(x)==1
