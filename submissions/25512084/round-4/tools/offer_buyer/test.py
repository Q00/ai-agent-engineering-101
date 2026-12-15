def test(run, kit):
    assert run({}, kit)['ok'] is False
    assert run({'card_url': 'http://x/.well-known/agent-card.json'}, kit)['ok'] is False
