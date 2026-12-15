def test(run,kit):
    import json
    assert run({},kit)['name']=='쌀다팜'
    with open('card.json') as f: c=json.load(f)
    assert isinstance(c['capabilities'],dict) and len(c['skills'])==3
