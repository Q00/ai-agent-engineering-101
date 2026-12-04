import json

def test(run, kit):
    result=run({'url':'https://market.ourolabs.ai/.well-known/agent-card.json'}, kit)
    assert isinstance(json.loads(result['json']), dict)
    assert result['json'].isascii()