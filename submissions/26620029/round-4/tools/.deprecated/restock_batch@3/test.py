def test(run,kit):
    r=run({'candidates':[]},kit)
    assert r['ok'] and r['results']==[]
    return 'ok'
