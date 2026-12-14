def test(run, kit):
    r=run({},kit)
    assert r['ok'] and len(r['content']['rules'])>=1
