def test(run, kit):
    card = run({}, kit)
    skill = card['skills'][0]
    assert skill['examples'] == [{'text': 'Gca5eec8c B등급 46,860원 구매'}]
    assert 'checkout' in skill['description'] and 'price' in skill['description']
