def test(run, kit):
    r=run({'path':'/.well-known/agent-card.json'}, kit)
    assert isinstance(r, dict)
    return True
