def test(run,kit):
    x=run({'paths':['/api/chain']},kit)
    assert isinstance(x,dict) and 'ok' in x
