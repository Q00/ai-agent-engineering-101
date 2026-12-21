def test(run,kit):
    r=run({'op':'card'},kit)
    assert r['written'] and r['available']==[] and '없음' in r['card']['description']
