def test(run, kit):
    r=run({'thread':'121153','text':'테스트 답글'}, kit)
    assert isinstance(r, dict)
    assert 'ok' in r
