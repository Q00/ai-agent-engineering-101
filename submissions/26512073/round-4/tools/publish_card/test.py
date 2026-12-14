def test(run, kit):
    assert '테스트' in run({'notice':'테스트'},kit)['description']
    assert '테스트' not in run({},kit)['description']