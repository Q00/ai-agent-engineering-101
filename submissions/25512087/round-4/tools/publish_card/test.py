def test(run,kit):
    r=run({},kit)
    assert r['published'] is True
    assert 'description' in r
    assert '단골 재방문 3% 할인' in r['description']
