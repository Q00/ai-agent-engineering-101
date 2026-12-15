def test(run,kit):
    r=run({'candidates':[]},kit)
    assert r['ok'] is True and r['results']==[]
    return 'ok'
