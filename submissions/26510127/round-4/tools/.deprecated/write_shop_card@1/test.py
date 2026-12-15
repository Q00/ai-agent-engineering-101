def test(run, kit):
    out=run({},kit)
    assert out['ok'] is True
    with open('card.json',encoding='utf-8') as f:
        x=f.read()
    assert 'honest_grade' in x and 'refund' in x
