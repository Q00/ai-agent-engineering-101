def test(run, kit):
    r=run({'paths':['/ROUND4.md']},kit)
    assert '/ROUND4.md' in r
    assert r['/ROUND4.md']['status']==200
