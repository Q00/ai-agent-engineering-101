def test(run, kit):
    r=run({},kit)
    assert r['ok']
    import json
    with open('card.json',encoding='utf-8') as f: c=json.load(f)
    assert set(c)=={'name','description','skills','products'}
    assert len(c['products'])<=8
