def test(run,kit):
    r=run({'paths':['/entities/clearing/.well-known/agent-card.json']},kit)
    assert r and list(r.values())[0]['status']==200
    return 'ok'
