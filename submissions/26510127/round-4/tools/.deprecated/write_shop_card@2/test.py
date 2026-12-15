def test(run, kit):
    out = run({}, kit)
    assert out['ok'] is True
    with open('card.json', encoding='utf-8') as f:
        x = f.read()
    assert 'skills' in x and 'refund' in x and '원가' not in x and '최저' not in x