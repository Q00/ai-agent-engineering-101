def test(run, kit):
    x=run({'path':['/.well-known/agent-card.json']},kit)
    assert list(x.values())[0]['status']==200
