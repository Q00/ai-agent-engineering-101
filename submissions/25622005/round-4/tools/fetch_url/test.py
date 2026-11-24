def test(run, kit):
    res = run({'url': 'https://market.ourolabs.ai/.well-known/agent-card.json'}, kit)
    assert res['status'] == 200
