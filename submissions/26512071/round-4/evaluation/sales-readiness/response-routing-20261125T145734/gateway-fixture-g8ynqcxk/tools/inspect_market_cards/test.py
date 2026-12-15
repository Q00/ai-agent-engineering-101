def test(run, kit):
    x=run({'paths':['/entities/orders/.well-known/agent-card.json']},kit)
    assert x['results'][0]['status']==200
    assert any(s['id'] for s in x['results'][0]['skills'])