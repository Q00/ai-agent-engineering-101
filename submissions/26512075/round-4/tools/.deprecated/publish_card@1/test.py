def test(run,kit):
    import json
    r=run({},kit); assert r['published']
    with open('card.json',encoding='utf-8') as f: c=json.load(f)
    assert c['skills'][0]['id']=='stock_inquiry' and '확정되지' in c['description']