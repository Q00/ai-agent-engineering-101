def test(run, kit):
    assert run({},kit)['name']==kit.name
