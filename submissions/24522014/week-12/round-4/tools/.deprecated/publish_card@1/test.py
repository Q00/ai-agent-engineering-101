def test(run, kit):
    x=run({},kit)
    assert x['name']==kit.name
    with open('card.json',encoding='utf-8') as f: assert 'skills' in f.read()
