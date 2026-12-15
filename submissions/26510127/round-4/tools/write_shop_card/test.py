def test(run, kit):
    r=run({},kit)
    assert r['ok'] is True
    assert r['skus'] >= 0
    assert 'cost' not in open('card.json',encoding='utf-8').read().lower()
