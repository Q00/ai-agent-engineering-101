def test(run, kit):
    x = run({}, kit)
    assert x['name'] == kit.name
    assert 'skills' in x
    assert 'http' not in x['skills'][0]
    assert 'description' in x
