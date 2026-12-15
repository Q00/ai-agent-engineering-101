def test(run, kit):
    x = run({'url':'https://market.ourolabs.ai/.well-known/agent-card.json'}, kit)
    assert isinstance(x, dict)
