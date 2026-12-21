def test(run,kit):
    r=run({'ids':['김경천-019d']},kit)
    assert r['path']=='data/people.db'
    assert r['people']==1
