def test(run,kit):
    x=run({'paths':['/api/chain']},kit)
    assert isinstance(x,dict) and x.get('ok') is True and isinstance(x.get('results'),list)
