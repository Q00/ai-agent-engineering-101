def test(run,kit):
    r=run({'op':'card'},kit)
    assert r['written'] and '재고' in r['card']['description']
