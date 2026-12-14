def test(run, kit):
    data=run({'url':'https://market.ourolabs.ai/.well-known/agent-card.json'}, kit)
    assert isinstance(data, dict)
    assert 'entities' in data or 'id' in data