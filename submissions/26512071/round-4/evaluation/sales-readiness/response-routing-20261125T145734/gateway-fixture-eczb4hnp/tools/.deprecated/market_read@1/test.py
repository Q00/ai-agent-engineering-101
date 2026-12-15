def test(run, kit):
    result=run({'paths':['//evil.example/x']},kit)
    assert result['results'][0]['error']=='invalid path'
    assert run({'paths':'bad'},kit)['error']=='invalid paths'
