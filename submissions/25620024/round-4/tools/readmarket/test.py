def test(run,kit):
    r=run({'paths':['/ROUND4.md']},kit)
    assert '/ROUND4.md' in r
    assert 'status' in r['/ROUND4.md']
