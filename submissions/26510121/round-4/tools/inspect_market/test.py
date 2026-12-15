def test(run, kit):
    x=run({'paths':['/.well-known/agent-card.json']},kit)
    assert x['/.well-known/agent-card.json']['status']==200
