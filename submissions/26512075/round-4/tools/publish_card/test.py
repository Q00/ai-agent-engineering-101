def test(run,kit):
    import json
    r=run({},kit); assert r['published'] and 'G08f8a849' in r['description'] and '변동' in r['description']
    with open('card.json',encoding='utf-8') as f: c=json.load(f)
    assert c['skills'][0]['id']=='stock_inquiry'
