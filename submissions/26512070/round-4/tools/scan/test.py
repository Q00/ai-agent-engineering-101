def test(run,kit):
    x=run({'paths':['/api/village'],'buyer_only':True},kit)
    assert isinstance(x,list) and len(x)==1
