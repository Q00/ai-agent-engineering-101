import json

def test(run, kit):
    x=run({},kit)
    assert x['name']==kit.name
    assert 'skills' in x
    assert 'http' not in x['skills'][0]
    with open('card.json',encoding='utf-8') as f:
        s=json.load(f)
        assert 'academy-' not in json.dumps(s,ensure_ascii=False)
        assert 'http' not in s['skills'][0]
